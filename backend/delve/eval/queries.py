"""Build `eval/datasets/queries.jsonl`: 50 search queries with relevance sets (MAIN_PROMPT §9).

A query is an OpenAlex topic name; its relevant set is every canonical paper in our corpus whose
OpenAlex `primary_topic` is that topic. OpenAlex assigns topics with a classifier over title,
abstract, venue and citations, so the labels are not built from our own index. Topics with 6-40
papers qualify; 50 are drawn round-robin across OpenAlex fields (seed 42), then split 20 dev /
30 test. The file is committed after a hand check (see eval/datasets/README.md).

python -m delve.eval build-queries
"""

import json
import random
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from delve.core.settings import get_settings
from delve.db.models import Paper
from delve.dedup.authors import canonical_of
from delve.eval.common import SEED, datasets_dir
from delve.ingest.bronze import Store

N_QUERIES, N_DEV, MIN_REL, MAX_REL = 50, 20, 6, 40
# Hand check (24-11): these OpenAlex topic names don't describe their papers, so the query text
# is rewritten to what a member would type for that set. The relevance sets are unchanged.
REWRITE = {
    "T13706": "operations research and optimization",  # "Management and Optimization Techniques"
    "T11742": "development economics theory",  # "Economic Theory and Policy"
    "T13364": "data protection law and regulation",  # "Digitalization, Law, and Regulation"
    "T14362": "competition law and antitrust",  # "Diverse Legal and Medical Studies"
    "T13806": "applied mathematics and numerical methods",  # "Mathematical and Computational..."
    "T12010": "public policy evaluation",  # "Evaluation and Performance Assessment"
    "T13235": "organisational behaviour and management",  # "Management Theory and Practice"
    "T14517": "history of science",  # "Diverse Historical and Scientific Studies"
}


def _short(url: str | None) -> str | None:
    return url.rsplit("/", 1)[-1] if url else None


def primary_topics(store: Store) -> dict[str, dict]:
    """OpenAlex work id -> {id, name, field} from every OpenAlex response in bronze."""
    bucket = get_settings().bronze_bucket
    out = {}
    for key in sorted(store.keys(bucket, "openalex/")):
        if not key.endswith(".json") or key.endswith(".meta.json"):
            continue
        for w in json.loads(store.get(bucket, key)).get("results", []):
            t = w.get("primary_topic")
            if t and w.get("id"):
                out[_short(w["id"])] = {
                    "id": _short(t["id"]),
                    "name": t["display_name"],
                    "field": (t.get("field") or {}).get("display_name", ""),
                }
    return out


def topic_sets(db: Session, store: Store) -> tuple[dict, dict]:
    """(topic id -> relevant canonical paper keys, topic id -> topic info)."""
    canon = canonical_of(db)
    oa_of = dict(db.execute(select(Paper.id, Paper.openalex_id)).all())
    rows = db.execute(select(Paper.id, Paper.openalex_id).where(Paper.openalex_id.isnot(None)))
    rel: dict = defaultdict(set)
    info = {}
    topics = primary_topics(store)
    for pid, wid in rows:
        t = topics.get(wid)
        root = canon.get(pid, pid)
        if t and oa_of.get(root):
            rel[t["id"]].add(f"openalex:{oa_of[root]}")
            info[t["id"]] = t
    return rel, info


def build(db: Session, store: Store) -> list[dict]:
    rel, info = topic_sets(db, store)
    eligible = sorted(t for t, s in rel.items() if MIN_REL <= len(s) <= MAX_REL)
    rng = random.Random(SEED)
    by_field: dict = defaultdict(list)
    for t in eligible:
        by_field[info[t]["field"]].append(t)
    for ts in by_field.values():
        rng.shuffle(ts)
    chosen: list[str] = []
    while len(chosen) < N_QUERIES and any(by_field.values()):
        for f in sorted(by_field):
            if by_field[f] and len(chosen) < N_QUERIES:
                chosen.append(by_field[f].pop())
    order = chosen[:]
    rng.shuffle(order)
    dev = set(order[:N_DEV])
    out = [
        {
            "id": f"q{i + 1:02d}",
            "query": REWRITE.get(t, info[t]["name"]),
            "topic_name": info[t]["name"],
            "split": "dev" if t in dev else "test",
            "field": info[t]["field"],
            "source": f"openalex_topic:{t}",
            "relevant": sorted(rel[t]),
        }
        for i, t in enumerate(chosen)
    ]
    path = datasets_dir() / "queries.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(q) + "\n" for q in out))
    return out


def load() -> list[dict]:
    path = datasets_dir() / "queries.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
