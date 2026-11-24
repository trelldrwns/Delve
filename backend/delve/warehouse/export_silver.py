"""Postgres -> silver: member activity and the dimensions the gold layer needs, as Parquet.

silver/{entity}/part-0.parquet, a full snapshot per run (overwritten, so re-runs never duplicate).
Timestamps are exported as IST wall-clock time (`at time zone 'Asia/Kolkata'`), so every
day/week in gold is an IST calendar day, the same days the trends job uses.

Never exported: private notes (`saves.note`), collection names, post/comment text, passwords,
emails. Gold only needs ids, types, dates and counts.

Derived tables written here too (they need Python, not SQL):
  search_topics    nearest topic per search query (the trends job's embedding rule)
  topic_clusters   Ward clusters per topic (`topic_clusters.py`)
  topic_linkage    the Ward linkage matrix, for the dendrogram
  member_layout    a seeded spring layout of the member graph, for the community map
"""

import io
import uuid
from datetime import datetime

import networkx as nx
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import text
from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.graph.pagerank import member_graph
from delve.ingest.bronze import Store
from delve.trends.counts import query_topics
from delve.warehouse import topic_clusters

SEED = 42
IST = "at time zone 'Asia/Kolkata'"

ENTITIES = {
    "schools": "select id, name, slug from schools",
    "topics": "select id, slug, name, school_id from topics",
    "users": f"""select id, handle, name, role::text as role, school_id, is_synthetic,
                 community_id, pagerank, created_at {IST} as created_at from users""",
    "papers": f"""select id, kind::text as kind, title, year, venue, canonical, is_synthetic,
                  cited_by_count, pagerank, created_at {IST} as created_at from papers""",
    "paper_sources": "select paper_id, source::text as source from paper_sources",
    "paper_topics": "select paper_id, topic_id, score from paper_topics",
    "posts": f"""select id, author_id, type::text as type, is_resolved, is_hidden, is_synthetic,
                 comment_count, upvote_count, created_at {IST} as created_at from posts""",
    "post_topics": "select post_id, topic_id from post_topics",
    "post_attachments": "select post_id, paper_id from post_attachments where paper_id is not null",
    "comments": f"""select id, post_id, parent_id, author_id, is_hidden, is_synthetic,
                    created_at {IST} as created_at from comments""",
    "votes": f"""select user_id, target_type::text as target_type, target_id, value,
                 created_at {IST} as created_at from votes""",
    "saves": f"""select id, user_id, paper_id, collection_id is not null as in_collection,
                 is_synthetic, created_at {IST} as created_at from saves""",
    "follows": f"""select follower_id, followee_id, is_synthetic, created_at {IST} as created_at
                   from follows_user""",
    "events": f"""select id, user_id, type::text as type, entity_type, entity_id,
                  lower(trim(query)) as query, is_synthetic, ts {IST} as ts from events""",
}


def _table(rows: list[dict], names: list[str]) -> pa.Table:
    """UUIDs become strings; an all-null (or empty) column becomes a string column, so DuckDB
    always sees the column with a usable type."""
    cols = {}
    for n in names:
        vals = [r[n] for r in rows]
        if any(isinstance(v, uuid.UUID) for v in vals):
            vals = [None if v is None else str(v) for v in vals]
        arr = pa.array(vals)
        cols[n] = arr.cast(pa.string()) if pa.types.is_null(arr.type) else arr
    return pa.table(cols) if names else pa.table({})


def _put(store: Store, entity: str, table: pa.Table) -> None:
    buf = io.BytesIO()
    pq.write_table(table, buf)
    store.put(get_settings().silver_bucket, f"{entity}/part-0.parquet", buf.getvalue())


def _dump(db: Session, store: Store, entity: str, sql: str) -> int:
    result = db.execute(text(sql))
    names = list(result.keys())
    rows = [dict(r._mapping) for r in result]
    _put(store, entity, _table(rows, names))
    return len(rows)


def _rows(store: Store, entity: str, rows: list[dict], names: list[str]) -> int:
    _put(store, entity, _table(rows, names))
    return len(rows)


def export(db: Session, store: Store) -> dict:
    """Write every silver activity table; returns row counts and the clustering summary."""
    store.ensure_bucket(get_settings().silver_bucket)
    counts = {e: _dump(db, store, e, sql) for e, sql in ENTITIES.items()}

    queries = sorted({q for (q,) in db.execute(text(
        "select distinct lower(trim(query)) from events "
        "where type = 'search' and coalesce(trim(query), '') <> ''"))})  # fmt: skip
    nearest = query_topics(db, queries)
    counts["search_topics"] = _rows(
        store, "search_topics",
        [{"query": q, "topic_id": str(t)} for q, t in sorted(nearest.items())],
        ["query", "topic_id"],
    )  # fmt: skip

    cl = topic_clusters.cluster(db)
    cols = ["id", "slug", "cluster_l1", "cluster_l2", "cluster_l1_label", "cluster_l2_label",
            "silhouette", "items"]  # fmt: skip
    counts["topic_clusters"] = _rows(store, "topic_clusters", cl["topics"], cols)
    counts["topic_linkage"] = _rows(
        store, "topic_linkage",
        [{"step": i, "a": a, "b": b, "dist": d, "size": n} for i, (a, b, d, n) in
         enumerate(cl["linkage"])], ["step", "a", "b", "dist", "size"],
    )  # fmt: skip

    g = member_graph(db).to_undirected()
    if len(g):  # largest component only: isolated members would squash the map into a corner
        g = g.subgraph(max(nx.connected_components(g), key=len))
    pos = nx.spring_layout(g, weight="weight", seed=SEED) if len(g) else {}
    counts["member_layout"] = _rows(
        store, "member_layout",
        [{"user_id": str(u), "x": float(p[0]), "y": float(p[1])} for u, p in
         sorted(pos.items(), key=lambda kv: str(kv[0]))], ["user_id", "x", "y"],
    )  # fmt: skip
    return {
        "rows": counts,
        "clusters": {
            k: cl[k] for k in ("k_l1", "k_l2", "silhouette_l1", "silhouette_l2", "scores")
        },
        "exported_at": datetime.now().isoformat(timespec="seconds"),
    }


ACTIVITY = list(ENTITIES) + ["search_topics", "topic_clusters", "topic_linkage", "member_layout"]
