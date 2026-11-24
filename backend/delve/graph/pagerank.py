"""PageRank on two graphs (MAIN_PROMPT §8.4), NetworkX, damping 0.85.

Citation graph  citing -> cited, in-corpus canonical papers only -> papers.pagerank
Member graph    directed, weighted -> users.pagerank, users.community_id (Louvain)
                follow 1.0 | reply 0.6 per reply, capped at 3 replies | upvote given 0.2 each,
                capped at 1.0 | co-save 0.3 both ways to each member's 5 most similar savers
                (Jaccard of saved-paper sets)
Spam guard      members with a confirmed spam flag are left out; edges from members with an
                open flag count 0.2x, so a vote ring can't lift its own PageRank.

Scores are stored as rank percentiles in [0, 1] (ties share the average rank), so they are on
the same scale as the search boost whatever the graph size.
"""

import logging
import time
from collections import defaultdict

import networkx as nx
from scipy.stats import rankdata
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from delve.db.models import Citation, Flag, FollowUser, Paper, Save, User

log = logging.getLogger("delve.graph")
DAMPING = 0.85
W_FOLLOW, W_REPLY, REPLY_CAP, W_UPVOTE, UPVOTE_CAP, W_COSAVE, COSAVE_K = (
    1.0, 0.6, 3, 0.2, 1.0, 0.3, 5
)  # fmt: skip
FLAGGED_FACTOR = 0.2
SEED = 42


def percentiles(scores: dict) -> dict:
    if not scores:
        return {}
    keys = sorted(scores, key=str)
    if len(keys) == 1:
        return {keys[0]: 1.0}
    r = rankdata([scores[k] for k in keys], method="average")
    return {k: float((x - 1) / (len(keys) - 1)) for k, x in zip(keys, r, strict=True)}


def citation_graph(db: Session) -> nx.DiGraph:
    g = nx.DiGraph()
    g.add_nodes_from(sorted(db.scalars(select(Paper.id).where(Paper.canonical)), key=str))
    edges = db.execute(select(Citation.citing_id, Citation.cited_id)).all()
    g.add_edges_from((a, b) for a, b in edges if a in g and b in g and a != b)
    return g


def _spam_sets(db: Session) -> tuple[set, set]:
    rows = db.execute(select(Flag.entity_id, Flag.status).where(Flag.entity_type == "user"))
    confirmed, flagged = set(), set()
    for uid, status in rows:
        if status == "confirmed":
            confirmed.add(uid)
        elif status == "open":
            flagged.add(uid)
    return confirmed, flagged


def member_graph(db: Session) -> nx.DiGraph:
    confirmed, flagged = _spam_sets(db)
    users = [
        u for u in db.scalars(select(User.id).where(User.role != "admin")) if u not in confirmed
    ]
    g = nx.DiGraph()
    g.add_nodes_from(sorted(users, key=str))
    w: dict = defaultdict(float)

    def add(a, b, x):
        if a != b and a in g and b in g:
            w[(a, b)] += x * (FLAGGED_FACTOR if a in flagged else 1.0)

    for a, b in db.execute(select(FollowUser.follower_id, FollowUser.followee_id)):
        add(a, b, W_FOLLOW)
    replies = db.execute(
        text(
            "select c.author_id, coalesce(pc.author_id, p.author_id), count(*) "
            "from comments c join posts p on p.id = c.post_id "
            "left join comments pc on pc.id = c.parent_id group by 1, 2"
        )
    )
    for a, b, n in replies:
        add(a, b, W_REPLY * min(n, REPLY_CAP))
    votes = db.execute(
        text(
            "select v.user_id, coalesce(p.author_id, c.author_id), count(*) from votes v "
            "left join posts p on v.target_type = 'post' and p.id = v.target_id "
            "left join comments c on v.target_type = 'comment' and c.id = v.target_id "
            "where v.value > 0 group by 1, 2"
        )
    )
    for a, b, n in votes:
        if b is not None:
            add(a, b, min(W_UPVOTE * n, UPVOTE_CAP))
    for a, b in co_savers(db, set(g.nodes)):
        add(a, b, W_COSAVE)
    g.add_weighted_edges_from((a, b, x) for (a, b), x in sorted(w.items(), key=str))
    return g


def co_savers(db: Session, users: set) -> list[tuple]:
    """Each member's COSAVE_K most similar savers (Jaccard of saved papers), as both-way pairs."""
    saved: dict = defaultdict(set)
    for u, p in db.execute(select(Save.user_id, Save.paper_id)):
        if u in users:
            saved[u].add(p)
    ids = sorted(saved, key=str)
    pairs = set()
    for a in ids:
        sims = []
        for b in ids:
            if a != b and (inter := len(saved[a] & saved[b])):
                sims.append((inter / len(saved[a] | saved[b]), str(b), b))
        for _, _, b in sorted(sims, reverse=True)[:COSAVE_K]:
            pairs.update({(a, b), (b, a)})
    return sorted(pairs, key=str)


def communities(g: nx.DiGraph) -> dict:
    """Louvain on the undirected weighted graph; ids ordered by community size (0 = largest)."""
    u = nx.Graph()
    u.add_nodes_from(g.nodes)
    for a, b, d in g.edges(data=True):
        prev = u.get_edge_data(a, b, {}).get("weight", 0.0)
        u.add_edge(a, b, weight=prev + d.get("weight", 1.0))
    parts = nx.community.louvain_communities(u, weight="weight", seed=SEED)
    parts = sorted(parts, key=lambda c: (-len(c), min(str(x) for x in c)))
    return {n: i for i, c in enumerate(parts) for n in c}


def stats(g: nx.DiGraph, scores: dict, label: dict) -> dict:
    top = sorted(scores, key=lambda n: (-scores[n], str(n)))[:10]
    return {
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "density": round(nx.density(g), 6),
        "top10": [{"id": str(n), "label": label.get(n), "pagerank": scores[n]} for n in top],
    }


def run(db: Session) -> dict:
    t0 = time.perf_counter()
    cg = citation_graph(db)
    pr = nx.pagerank(cg, alpha=DAMPING) if cg.number_of_nodes() else {}
    titles = dict(db.execute(select(Paper.id, Paper.title).where(Paper.id.in_(top_ids(pr)))).all())
    out = {"citation": stats(cg, pr, titles)}
    pct = percentiles(pr)
    db.execute(update(Paper).where(~Paper.canonical).values(pagerank=None))
    if pct:
        db.execute(update(Paper), [{"id": k, "pagerank": v} for k, v in pct.items()])

    mg = member_graph(db)
    mpr = nx.pagerank(mg, alpha=DAMPING, weight="weight") if mg.number_of_nodes() else {}
    comm = communities(mg) if mg.number_of_nodes() else {}
    handles = dict(db.execute(select(User.id, User.handle).where(User.id.in_(top_ids(mpr)))).all())
    out["member"] = stats(mg, mpr, handles) | {"communities": len(set(comm.values()))}
    mpct = percentiles(mpr)
    db.execute(update(User).values(pagerank=None, community_id=None))
    if mpct:
        db.execute(
            update(User),
            [{"id": k, "pagerank": v, "community_id": comm.get(k)} for k, v in mpct.items()],
        )
    db.commit()
    out["ms"] = int((time.perf_counter() - t0) * 1000)
    log.info(
        "pagerank",
        extra={
            "citation_edges": out["citation"]["edges"],
            "member_edges": out["member"]["edges"],
            "communities": out["member"]["communities"],
            "ms": out["ms"],
        },
    )
    return out


def top_ids(scores: dict, n: int = 10) -> list:
    return sorted(scores, key=lambda k: (-scores[k], str(k)))[:n] if scores else []
