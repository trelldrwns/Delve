"""bronze -> silver: parse one raw object into typed Parquet tables in MinIO.

silver/{works|articles}/{bronze key}.parquet, silver/authorships/..., silver/references/...
The silver key mirrors the bronze key, so re-transforming an object overwrites, never duplicates.
"""

import hashlib
import io
import json
from datetime import datetime

import pyarrow as pa
import pyarrow.parquet as pq

from delve.core.settings import get_settings
from delve.ingest.bronze import Store, meta_key, source_of
from delve.ingest.schema import AUTHORSHIPS, REFERENCES, WORKS
from delve.ingest.sources import arxiv, openalex, rss, semantic_scholar, user

PARSERS = {
    "openalex": openalex.parse,
    "arxiv": arxiv.parse,
    "semantic_scholar": semantic_scholar.parse,
    "rss": rss.parse,
    "user": user.parse,
}
# `updated` is excluded: OpenAlex bumps it without changing anything we load
UNHASHED = ("bronze_key", "fetched_at", "content_hash", "updated", "is_synthetic")
HASHED = [f for f in WORKS.names if f not in UNHASHED]


def content_hash(w: dict, author_names: list[str]) -> str:
    """Stable hash of everything we load from a record, so unchanged records are skipped."""
    payload = {f: w[f] for f in HASHED} | {"authors": author_names}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _parquet(table: pa.Table) -> bytes:
    buf = io.BytesIO()
    pq.write_table(table, buf)
    return buf.getvalue()


def read_parquet(data: bytes) -> pa.Table:
    return pq.read_table(io.BytesIO(data))


def transform(store: Store, key: str) -> tuple[pa.Table, pa.Table, pa.Table]:
    s = get_settings()
    source = source_of(key)
    meta = json.loads(store.get(s.bronze_bucket, meta_key(key)))
    raw = store.get(s.bronze_bucket, key)
    if key.endswith(".html"):  # a member-pasted web page: the parser needs the fetched URL
        works, auths, refs = user.parse_page(raw, meta["url"])
    else:
        works, auths, refs = PARSERS[source](raw)

    names: dict[str, list[str]] = {}
    for a in sorted(auths, key=lambda a: a["position"]):
        a["source"] = source
        names.setdefault(a["source_id"], []).append(a["raw_name"])
    fetched_at = datetime.fromisoformat(meta["fetched_at"])
    for w in works:
        w.update(source=source, bronze_key=key, fetched_at=fetched_at)
        w["content_hash"] = content_hash(w, names.get(w["source_id"], []))

    tables = (
        pa.Table.from_pylist(works, schema=WORKS),
        pa.Table.from_pylist(auths, schema=AUTHORSHIPS),
        pa.Table.from_pylist(refs, schema=REFERENCES),
    )
    stem = key.rsplit(".", 1)[0]
    entity = "articles" if source == "rss" else "works"
    for name, table in zip((entity, "authorships", "references"), tables, strict=True):
        if table.num_rows:
            store.put(s.silver_bucket, f"{name}/{stem}.parquet", _parquet(table))
    return tables


def all_references(store: Store) -> pa.Table:
    """Every reference edge seen so far (citing work -> cited OpenAlex ID)."""
    bucket = get_settings().silver_bucket
    parts = [read_parquet(store.get(bucket, k)) for k in store.keys(bucket, "references/")]
    return pa.concat_tables(parts) if parts else REFERENCES.empty_table()
