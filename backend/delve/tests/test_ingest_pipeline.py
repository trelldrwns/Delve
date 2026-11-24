"""End-to-end ingestion against recorded fixture responses (httpx MockTransport), real Postgres
and real MinIO (test buckets): bronze -> silver -> Postgres, dedup, citations, idempotency,
incremental runs and the snapshot round trip."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import func, select
from tenacity import wait_none

from delve.core.settings import get_settings
from delve.db.models import Author, IngestRun, Paper, PaperSource, RagChunk
from delve.db.session import SessionLocal
from delve.ingest import pipeline, snapshot
from delve.ingest.bronze import bronze_objects, get_store, meta_key
from delve.ingest.load import Counts, load_works
from delve.ingest.schema import work
from delve.ingest.sources import base
from delve.ingest.sources.openalex import OpenAlex
from delve.tests.conftest import truncate_all
from delve.text import embeddings

FIX = Path(__file__).parent / "fixtures"
TEST_CONFIG = {
    "sources.yaml": {
        "openalex": {"per_topic": 10, "expansion": 50},
        "arxiv": {"per_category": 10, "categories": {"machine learning": "cs.LG"}},
        "semantic_scholar": {"enrich_limit": 50},
    },
    "feeds.yaml": {"feeds": [{"name": "Research News", "url": "https://news.example.org/feed"}]},
}


class FakeApi:
    """Serves the fixtures by host and records every request."""

    def __init__(self) -> None:
        self.openalex_search = "openalex_search.json"
        self.arxiv = "arxiv.xml"
        self.etag = '"rss-v1"'
        self.fail_first = 0
        self.arxiv_down = ""  # arXiv category that always answers 429
        self.requests: list[httpx.Request] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        if self.fail_first:
            self.fail_first -= 1
            return httpx.Response(429)
        host = req.url.host
        if host == "api.openalex.org":
            by_id = "openalex:" in req.url.params["filter"]
            return httpx.Response(
                200,
                content=(
                    FIX / ("openalex_expand.json" if by_id else self.openalex_search)
                ).read_bytes(),
            )
        if host == "export.arxiv.org":
            if self.arxiv_down and self.arxiv_down in req.url.params["search_query"]:
                return httpx.Response(429)
            return httpx.Response(200, content=(FIX / self.arxiv).read_bytes())
        if host == "api.semanticscholar.org":
            return httpx.Response(200, content=(FIX / "s2_batch.json").read_bytes())
        if host == "news.example.org":
            if req.headers.get("if-none-match") == self.etag:
                return httpx.Response(304)
            return httpx.Response(
                200, content=(FIX / "rss.xml").read_bytes(), headers={"etag": self.etag}
            )
        return httpx.Response(404)

    def to(self, host: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.host == host]


def fake_embed(texts: list[str]) -> list[list[float]]:
    out = []
    for t in texts:
        d = hashlib.sha256(t.encode()).digest()
        v = [(d[i % 32] - 127.5) / 127.5 for i in range(384)]
        n = sum(x * x for x in v) ** 0.5
        out.append([x / n for x in v])
    return out


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(base.TokenBucket, "acquire", lambda self: None)
    monkeypatch.setattr(base, "wait_random_exponential", lambda **_: wait_none())
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    monkeypatch.setattr(pipeline, "topics", lambda: ["machine learning"])
    monkeypatch.setattr(pipeline, "_config", lambda name: TEST_CONFIG[name])
    s = get_settings()
    store = get_store()
    for b in (s.bronze_bucket, s.silver_bucket):
        store.ensure_bucket(b)
        store.remove_all(b)
    api = FakeApi()
    return SimpleNamespace(
        store=store, api=api, client=httpx.Client(transport=httpx.MockTransport(api))
    )


def runs(db, source: str) -> list[IngestRun]:
    return db.scalars(
        select(IngestRun).where(IngestRun.source == source).order_by(IngestRun.started_at)
    ).all()


def test_seed_live_loads_dedups_and_links(env):
    with SessionLocal() as db:
        stats = pipeline.seed_live(db, env.store, env.client)

        # W1001 W1002 W1003 W1009 (expansion) + arXiv 2402.00002 + 2 RSS articles
        assert stats["papers"] == 7
        assert stats["paper_sources"] == 9
        # W1001->W1002, W1001->W1009, W1002->W1003, W1003->W1001, W1009->W1001
        assert stats["citations"] == 5
        assert stats["embedded"] == 7 and stats["rag_chunks"] == 7
        assert stats["papers_with_abstract"] == 6  # RSS "A short note." is below MIN_SUMMARY

        # exact-ID dedup: one paper, three sources (OpenAlex, arXiv via arXiv ID, S2 via DOI)
        w1 = db.scalar(select(Paper).where(Paper.openalex_id == "W1001"))
        srcs = db.scalars(select(PaperSource.source).where(PaperSource.paper_id == w1.id)).all()
        assert sorted(srcs) == ["arxiv", "openalex", "semantic_scholar"]
        assert (w1.doi, w1.arxiv_id, w1.s2_id) == ("10.1000/gnn.1", "2401.00001", "s2aaa111")
        assert w1.cited_by_count == 99  # max over sources
        assert w1.venue == "Journal of Machine Learning"  # OpenAlex outranks S2 for fields

        # entity resolution: the arXiv "Anil Kumar" on W1001's own record joins OpenAlex A1 (and
        # S2 9001 merges in); the lone arXiv "Kumar, Anil" on another paper, with no co-author or
        # topic evidence, stays a separate author (a possible homonym)
        assert db.scalar(select(func.count()).select_from(Author)) == 4
        a1 = db.scalar(select(Author).where(Author.openalex_id == "A1"))
        assert a1.s2_id == "9001"

        # one-hop expansion fetched the cited-but-missing work by ID
        assert any(
            "openalex:W1009" in r.url.params["filter"] for r in env.api.to("api.openalex.org")
        )
        assert all(r.status == "ok" for r in db.scalars(select(IngestRun)))
        assert len(runs(db, "openalex")) == 2


def test_bronze_is_raw_and_keyless_and_retries(env):
    env.api.fail_first = 2  # two 429s, then success
    oa = OpenAlex(env.store, "run-x", env.client)
    oa.search("graphs", 10)

    assert len(env.api.requests) == 3 and len(oa.keys) == 1
    key = oa.keys[0]
    assert re.fullmatch(r"openalex/\d{4}/\d{2}/\d{2}/run-x/00001\.json", key)
    bucket = get_settings().bronze_bucket
    assert env.store.get(bucket, key) == (FIX / "openalex_search.json").read_bytes()
    meta_raw = env.store.get(bucket, meta_key(key)).decode()
    assert "test-oa-key" not in meta_raw
    meta = json.loads(meta_raw)
    assert meta["status"] == 200 and "api_key" not in meta["params"]
    sent = env.api.requests[-1]
    assert sent.url.params["api_key"] == "test-oa-key"  # sent, never stored
    assert "mailto:tests@example.org" in sent.headers["user-agent"]


def test_rerun_is_idempotent(env):
    with SessionLocal() as db:
        first = pipeline.seed_live(db, env.store, env.client)
        n_runs = len(db.scalars(select(IngestRun)).all())
        second = pipeline.seed_live(db, env.store, env.client)
        assert second == first  # identical counts and corpus hash
        again = db.scalars(select(IngestRun)).all()[n_runs:]
        assert again and all(r.new == 0 and r.updated == 0 for r in again)
        assert all(r.unchanged == r.fetched for r in again)


def test_incremental_fetches_only_new_or_changed(env):
    with SessionLocal() as db:
        pipeline.seed_live(db, env.store, env.client)
        env.api.openalex_search, env.api.arxiv = "openalex_incremental.json", "arxiv_empty.xml"
        env.api.requests.clear()
        today = datetime.now(UTC).date().isoformat()

        stats = pipeline.ingest_incremental(db, env.store, env.client)

        oa = env.api.to("api.openalex.org")
        assert oa and all(f"from_publication_date:{today}" in r.url.params["filter"] for r in oa)
        assert all(
            "submittedDate:[" in r.url.params["search_query"]
            for r in env.api.to("export.arxiv.org")
        )
        assert env.api.to("news.example.org")[0].headers["if-none-match"] == env.api.etag

        inc = runs(db, "openalex")[-1]
        assert (inc.mode, inc.new, inc.updated, inc.unchanged) == ("incremental", 1, 1, 1)
        assert runs(db, "rss")[-1].fetched == 0  # 304: nothing downloaded
        assert stats["papers"] == 8

        # the changed abstract was re-embedded and re-chunked
        w2 = db.scalar(select(Paper).where(Paper.openalex_id == "W1002"))
        assert w2.abstract == "Message passing works even better."
        chunk = db.scalar(select(RagChunk.text).where(RagChunk.paper_id == w2.id))
        assert chunk.endswith("even better.")
        assert list(w2.embedding) == pytest.approx(fake_embed([chunk])[0], abs=1e-6)


def test_snapshot_replays_offline_to_the_same_corpus(env, tmp_path):
    with SessionLocal() as db:
        live = pipeline.seed_live(db, env.store, env.client)
    manifest = snapshot.write(env.store, tmp_path)
    assert manifest["responses_by_source"] == {
        "arxiv": 1,
        "openalex": 2,
        "rss": 1,
        "semantic_scholar": 1,
    }

    truncate_all()
    s = get_settings()
    env.store.remove_all(s.bronze_bucket)
    env.store.remove_all(s.silver_bucket)
    env.api.requests.clear()
    with SessionLocal() as db:
        replayed = pipeline.seed_snapshot(db, env.store, tmp_path)
        assert replayed == live
        assert env.api.requests == []  # no network
        assert len(bronze_objects(env.store)) == 5
        # replaying again: every object is in the manifest, so nothing is reprocessed
        assert pipeline.seed_snapshot(db, env.store, tmp_path) == live
        assert all(r.fetched == 0 for r in db.scalars(select(IngestRun)).all()[-4:])


def _rec(source: str, source_id: str, **ids) -> dict:
    w = work(source=source, source_id=source_id, title="Same paper", **ids)
    return w | {"content_hash": source_id, "bronze_key": "k", "fetched_at": datetime.now(UTC)}


def test_ids_that_bridge_two_papers_merge_them(env):
    with SessionLocal() as db:
        c = Counts()
        load_works(db, [_rec("openalex", "W1", doi="10.1000/x", openalex_id="W1")], [], c)
        load_works(db, [_rec("arxiv", "2401.1", arxiv_id="2401.1")], [], c)
        assert db.scalar(select(func.count()).select_from(Paper).where(Paper.canonical)) == 2
        # an S2 record carrying both IDs proves they are one paper
        load_works(
            db,
            [_rec("semantic_scholar", "s2x", doi="10.1000/x", arxiv_id="2401.1", s2_id="s2x")],
            [],
            c,
        )

        keep = db.scalars(select(Paper).where(Paper.canonical)).one()
        dup = db.scalars(select(Paper).where(~Paper.canonical)).one()
        assert dup.merged_into == keep.id
        assert (keep.doi, keep.arxiv_id, keep.s2_id) == ("10.1000/x", "2401.1", "s2x")
        sources = db.scalars(select(PaperSource.paper_id)).all()
        assert sources == [keep.id] * 3


def test_arxiv_category_that_keeps_429ing_is_skipped(env, monkeypatch):
    cfg = {**TEST_CONFIG["sources.yaml"]}
    cfg["arxiv"] = {"per_category": 10, "categories": {"ml": "cs.LG", "ro": "cs.RO"}}
    monkeypatch.setattr(
        pipeline, "_config", lambda n: cfg if n == "sources.yaml" else TEST_CONFIG[n]
    )
    env.api.arxiv_down = "cs.RO"
    with SessionLocal() as db:
        pipeline.seed_live(db, env.store, env.client)
        # cs.LG (2 fixture entries) still loads; the watermark stays unset so cs.RO is retried
        assert (
            db.scalar(
                select(func.count()).select_from(PaperSource).where(PaperSource.source == "arxiv")
            )
            == 2
        )
        assert runs(db, "arxiv")[-1].status != "failed"
        assert pipeline.state.get_state(db, "arxiv").watermark is None
        assert pipeline.state.get_state(db, "openalex").watermark is not None


def test_ingest_eval_incremental_then_reprocess_is_idempotent(env, tmp_path):
    from delve.eval.ingest import measure

    with SessionLocal() as db:
        live = pipeline.seed_live(db, env.store, env.client)
    snapshot.write(env.store, tmp_path)
    truncate_all()
    s = get_settings()
    env.store.remove_all(s.bronze_bucket)
    env.store.remove_all(s.silver_bucket)
    with SessionLocal() as db:
        out = measure(db, env.store, tmp_path)
    assert out["idempotent"]
    assert out["stages"][1]["new"] > 0  # the held-out objects are new on the incremental night
    assert out["stages"][2]["records"] == 0  # replay: the manifest skips every object
    assert out["full_reprocess_new_rows"] == 0
    assert out["corpus_hash"] == live["corpus_hash"]


def test_snapshot_replay_ignores_bronze_outside_the_snapshot(env, tmp_path):
    from delve.ingest import state

    with SessionLocal() as db:
        pipeline.seed_live(db, env.store, env.client)
    snapshot.write(env.store, tmp_path)
    s = get_settings()
    # a later live pull sitting in bronze must not leak into a snapshot replay
    first = snapshot.keys(tmp_path)[0]
    stem, ext = first.rsplit(".", 1)
    extra = f"{stem}-later.{ext}"
    env.store.put(s.bronze_bucket, extra, env.store.get(s.bronze_bucket, first))
    truncate_all()
    with SessionLocal() as db:
        pipeline.seed_snapshot(db, env.store, tmp_path)
        assert state.is_processed(db, first)
        assert not state.is_processed(db, extra)
