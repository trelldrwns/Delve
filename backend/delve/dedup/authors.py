"""Author entity resolution (MAIN_PROMPT §8.3).

Mentions   every authorship in silver, from every source (a paper's `paper_authors` keeps only
           the first source's list, so silver is the full picture)
Normalise  NFKD, accents and punctuation stripped, "Last, First" parsed (`names.parse_name`)
Block      surname + first initial
Hard IDs   the same OpenAlex/S2 author ID or ORCID is the same person; two different IDs from
           the same source are different people (cannot-link), as are two positions on one record
Features   Jaro-Winkler on full names, initial compatibility, co-author surname Jaccard, cosine of
           the two papers' embeddings (topic similarity), exact normalised-name match.
           Affiliation is not in silver (no source parser keeps it), so it is left out.
Decide     threshold rule (production) vs logistic regression (evaluation, `delve.eval.authors`)
Cluster    union-find, strongest pairs first, never joining two clusters with conflicting IDs
"""

import logging
import time
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pyarrow as pa
from rapidfuzz.distance import JaroWinkler
from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.db.models import Author, AuthorAlias, MemberAuthorLink, Paper, PaperAuthor, PaperSource
from delve.dedup.names import Name, UnionFind, initials_compatible, parse_name
from delve.ingest.bronze import Store
from delve.ingest.schema import AUTHORSHIPS
from delve.ingest.silver import read_parquet
from delve.text.normalise import normalise_name

log = logging.getLogger("delve.dedup.authors")
FEATURES = ("jw", "initials", "coauthor", "topic", "exact", "full_given")
NAMESPACE = {"openalex": "openalex", "semantic_scholar": "s2"}


@dataclass
class Mention:
    source: str
    source_id: str
    position: int
    raw: str
    name: Name
    paper: uuid.UUID | None  # canonical paper of the record
    hard: str | None  # "openalex:A123" / "s2:456"
    orcid: str | None
    coauthors: frozenset[str]  # surnames of the other authors on the record

    @property
    def record(self) -> tuple[str, str]:
        return self.source, self.source_id


def all_authorships(store: Store) -> pa.Table:
    bucket = get_settings().silver_bucket
    parts = [read_parquet(store.get(bucket, k)) for k in sorted(store.keys(bucket, "authorships/"))]
    return pa.concat_tables(parts) if parts else AUTHORSHIPS.empty_table()


def canonical_of(db: Session) -> dict[uuid.UUID, uuid.UUID]:
    """paper id -> its canonical paper id (follows merged_into chains)."""
    merged = dict(db.execute(select(Paper.id, Paper.merged_into)).tuples().all())

    def root(p):
        seen = 0
        while merged.get(p) and seen < 50:
            p, seen = merged[p], seen + 1
        return p

    return {p: root(p) for p in merged}


def build_mentions(db: Session, store: Store) -> list[Mention]:
    canon = canonical_of(db)
    paper_of = {
        (s, i): canon.get(p)
        for s, i, p in db.execute(
            select(PaperSource.source, PaperSource.source_id, PaperSource.paper_id)
        )
    }
    # a re-fetched record has several silver files: the newest (last key) wins per position
    latest = {
        (a["source"], a["source_id"], a["position"]): a for a in all_authorships(store).to_pylist()
    }
    by_record: dict = defaultdict(list)
    for key in sorted(latest, key=lambda k: (k[0], k[1], k[2])):
        by_record[key[:2]].append(latest[key])
    out = []
    for rec, auths in by_record.items():
        if rec not in paper_of:  # silver left over from a source row that was removed
            continue
        names = [parse_name(a["raw_name"]) for a in auths]
        for i, (a, name) in enumerate(zip(auths, names, strict=True)):
            if not name.surname:
                continue
            ns = NAMESPACE.get(a["source"])
            ext = a.get("author_ext_id")
            out.append(
                Mention(
                    source=a["source"],
                    source_id=a["source_id"],
                    position=a["position"],
                    raw=a["raw_name"],
                    name=name,
                    paper=paper_of[rec],
                    hard=f"{ns}:{ext}" if ns and ext else None,
                    orcid=a.get("orcid"),
                    coauthors=frozenset(n.surname for j, n in enumerate(names) if j != i) - {""},
                )
            )
    return out


def paper_vectors(db: Session, mentions: list[Mention]) -> dict[uuid.UUID, np.ndarray]:
    ids = {m.paper for m in mentions if m.paper}
    rows = db.execute(
        select(Paper.id, Paper.embedding).where(Paper.id.in_(ids), Paper.embedding.isnot(None))
    )
    return {pid: np.asarray(v, dtype=np.float32) for pid, v in rows}


# ---------- pairs ----------


def hard_relation(a: Mention, b: Mention) -> int:
    """+1 same person by ID, -1 different people by ID or same record, 0 unknown."""
    if a.orcid and a.orcid == b.orcid:
        return 1
    if a.record == b.record:
        return -1
    if a.hard and b.hard and a.hard.split(":")[0] == b.hard.split(":")[0]:
        return 1 if a.hard == b.hard else -1
    return 0


def features(a: Mention, b: Mention, vecs: dict) -> dict[str, float]:
    union = a.coauthors | b.coauthors
    va, vb = vecs.get(a.paper), vecs.get(b.paper)
    return {
        "jw": JaroWinkler.similarity(a.name.full, b.name.full),
        "initials": float(initials_compatible(a.name, b.name)),
        "coauthor": len(a.coauthors & b.coauthors) / len(union) if union else 0.0,
        "topic": float(va @ vb) if va is not None and vb is not None else 0.0,
        "exact": float(a.name.full == b.name.full),
        "full_given": float(_full(a.name) and _full(b.name)),
    }


def _full(n: Name) -> bool:
    return bool(n.given) and len(n.given[0]) > 1


def vector(f: dict) -> list[float]:
    return [f[k] for k in FEATURES]


def candidate_pairs(mentions: list[Mention]) -> list[tuple[int, int]]:
    """Index pairs in the same block whose identity the hard IDs don't already settle."""
    blocks: dict = defaultdict(list)
    for i, m in enumerate(mentions):
        blocks[m.name.block].append(i)
    out = []
    for idx in blocks.values():
        for x in range(len(idx)):
            for y in range(x + 1, len(idx)):
                if hard_relation(mentions[idx[x]], mentions[idx[y]]) == 0:
                    out.append((idx[x], idx[y]))
    return out


def rule(f: dict) -> float:
    """Compatible given names plus context: a shared co-author or the same research area.
    Full given names must also be close (Jaro-Winkler >= 0.85); an initial-only name ("J. Chen")
    needs stronger context. Returns a score in [0, 1]; >= 0.5 means "same person"."""
    if not f["initials"]:
        return 0.0
    if f["full_given"]:
        if f["jw"] < 0.85:
            return 0.0
        context = f["coauthor"] > 0 or f["topic"] >= 0.6
    else:
        context = f["coauthor"] > 0 or f["topic"] >= 0.8
    return 0.5 + f["jw"] / 2 if context else 0.0


def exact_name(f: dict) -> float:
    """Baseline: the same normalised name is the same person."""
    return f["exact"]


# ---------- clustering ----------


def cluster(
    mentions: list[Mention], vecs: dict, decide: Callable[[dict], float] = rule
) -> list[int]:
    """Cluster label per mention (index of its root mention)."""
    uf = UnionFind()
    ids: dict[int, dict[str, str]] = {}  # root -> {namespace: id}
    first: dict = {}
    for i, m in enumerate(mentions):
        uf.find(i)
        for key in filter(None, (m.hard, m.orcid and f"orcid:{m.orcid}")):
            if key in first:
                _join(uf, ids, first[key], i)
            else:
                first[key] = i
        if m.hard:
            ns, ext = m.hard.split(":", 1)
            ids.setdefault(uf.find(i), {}).setdefault(ns, ext)
    scored = []
    for x, y in candidate_pairs(mentions):
        s = decide(features(mentions[x], mentions[y], vecs))
        if s >= 0.5:
            scored.append((-s, x, y))
    for _, x, y in sorted(scored):
        _join(uf, ids, x, y)
    return [uf.find(i) for i in range(len(mentions))]


def _join(uf: UnionFind, ids: dict, x: int, y: int) -> bool:
    rx, ry = uf.find(x), uf.find(y)
    if rx == ry:
        return True
    a, b = ids.get(rx, {}), ids.get(ry, {})
    if any(a[k] != b[k] for k in a.keys() & b.keys()):
        return False  # two different IDs from one source: never the same person
    uf.union(rx, ry)
    ids[uf.find(rx)] = {**a, **b}
    return True


# ---------- write-back ----------


def resolve(db: Session, store: Store) -> dict:
    """Re-cluster every author mention and rewrite authors, aliases and paper_authors.
    Author rows are kept where possible (each cluster keeps the row most of its authorships
    point to), so member_author_links survive; rows left without a cluster are merged away."""
    t0 = time.perf_counter()
    mentions = build_mentions(db, store)
    labels = cluster(mentions, paper_vectors(db, mentions))
    canon = canonical_of(db)
    members: dict[int, list[Mention]] = defaultdict(list)
    by_slot: dict = {}
    for m, c in zip(mentions, labels, strict=True):
        members[c].append(m)
        by_slot.setdefault((m.paper, m.position, m.raw), c)

    pa_rows = db.execute(
        select(
            PaperAuthor.paper_id, PaperAuthor.position, PaperAuthor.raw_name, PaperAuthor.author_id
        )
    ).all()
    row_cluster = {}
    votes: dict[int, Counter] = defaultdict(Counter)
    for r in pa_rows:
        c = by_slot.get((canon.get(r.paper_id), r.position, r.raw_name))
        if c is not None:
            row_cluster[(r.paper_id, r.position)] = c
            votes[c][r.author_id] += 1
    by_ext = {}
    for a in db.execute(select(Author.id, Author.openalex_id, Author.s2_id)):
        if a.openalex_id:
            by_ext[f"openalex:{a.openalex_id}"] = a.id
        if a.s2_id:
            by_ext[f"s2:{a.s2_id}"] = a.id
    for c, ms in members.items():
        for m in ms:
            if m.hard in by_ext:
                votes[c][by_ext[m.hard]] += 0.5

    # biggest clusters choose first; an author row goes to one cluster only
    chosen: dict[int, uuid.UUID] = {}
    taken: set = set()
    for c in sorted(members, key=lambda c: (-len(members[c]), c)):
        if c not in votes:
            continue  # no authorship row and no author row: nothing to attach aliases to
        best = [a for a, _ in sorted(votes[c].items(), key=lambda kv: (-kv[1], str(kv[0])))]
        pick = next((a for a in best if a not in taken), None)
        if pick is None:
            author = Author(canonical_name=_display_name(members[c]))
            db.add(author)
            db.flush()
            pick = author.id
        chosen[c] = pick
        taken.add(pick)

    authors = {a.id: a for a in db.scalars(select(Author))}
    for c, aid in chosen.items():
        a = authors[aid]
        for m in members[c]:
            ns, _, ext = (m.hard or "").partition(":")
            if ns == "openalex" and not a.openalex_id:
                a.openalex_id = ext
            if ns == "s2" and not a.s2_id:
                a.s2_id = ext
            if m.orcid and not a.orcid:
                a.orcid = m.orcid

    moved, remap = 0, defaultdict(Counter)  # old author -> new authors (for member links)
    for r in pa_rows:
        c = row_cluster.get((r.paper_id, r.position))
        new = chosen.get(c) if c is not None else None
        if new and new != r.author_id:
            db.execute(
                update(PaperAuthor)
                .where(PaperAuthor.paper_id == r.paper_id, PaperAuthor.position == r.position)
                .values(author_id=new)
            )
            moved += 1
        remap[r.author_id][new or r.author_id] += 1
    _move_member_links(db, remap, taken)

    db.execute(delete(AuthorAlias))
    aliases = {(chosen[c], m.raw, m.source) for c, ms in members.items() if c in chosen for m in ms}
    if aliases:
        db.execute(
            insert(AuthorAlias),
            [
                {"author_id": a, "raw_name": raw, "normalised": normalise_name(raw), "source": s}
                for a, raw, s in sorted(aliases, key=lambda t: (str(t[0]), t[1], t[2]))
            ],
        )
    in_use = select(PaperAuthor.author_id).union(
        select(MemberAuthorLink.author_id), select(AuthorAlias.author_id)
    )
    n_removed = db.execute(delete(Author).where(Author.id.not_in(in_use))).rowcount
    db.commit()
    stats = {
        "mentions": len(mentions),
        "clusters": len(members),
        "authors": len(chosen),
        "rows_moved": moved,
        "authors_removed": n_removed,
        "ms": int((time.perf_counter() - t0) * 1000),
    }
    log.info("author resolution", extra=stats)
    return stats


def _display_name(ms: list[Mention]) -> str:
    counts = Counter(m.raw for m in ms)
    return max(counts, key=lambda n: (counts[n], len(n), n))


def _move_member_links(db: Session, remap: dict, kept: set) -> None:
    """A member linked to an author row that was merged away follows its authorships."""
    for old, news in remap.items():
        if old in kept:
            continue
        new = max(news, key=lambda a: (news[a], str(a)))
        if new == old:
            continue
        for link in db.scalars(select(MemberAuthorLink).where(MemberAuthorLink.author_id == old)):
            exists_ = db.get(MemberAuthorLink, (link.user_id, new))
            if exists_ is None:
                db.add(
                    MemberAuthorLink(
                        user_id=link.user_id,
                        author_id=new,
                        confidence=link.confidence,
                        is_synthetic=link.is_synthetic,
                    )
                )
            db.delete(link)
    db.flush()
