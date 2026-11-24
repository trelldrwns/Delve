"""Synthetic university: pure helpers, plus a small-scale end-to-end run on a tiny corpus
(real Postgres + MinIO test buckets, hash-based fake embedder)."""

import csv
import hashlib
import json
import random
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select, text

from delve.core.settings import get_settings
from delve.db.models import Author, Event, Paper, PaperSource, Post, User
from delve.db.session import SessionLocal
from delve.ingest import load, state
from delve.ingest.bronze import get_store
from delve.ingest.load import Counts
from delve.ingest.schema import authorship, work
from delve.ingest.sources import user
from delve.synth import corpus, run
from delve.synth.text import keyword_bank, name_variants
from delve.synth.university import DOMAIN, Scale, Spike
from delve.text import embeddings


def fake_embed(texts: list[str]) -> list[list[float]]:
    out = []
    for t in texts:
        d = hashlib.sha256(t.encode()).digest()
        v = [(d[i % 32] - 127.5) / 127.5 for i in range(384)]
        n = sum(x * x for x in v) ** 0.5
        out.append([x / n for x in v])
    return out


# ---------- pure helpers ----------


def test_name_variants():
    v = name_variants("Anil Kumar")
    assert v["initials_dotted"] == "A. Kumar"
    assert v["initials_plain"] == "A Kumar"
    assert v["last_comma_first"] == "Kumar, Anil"
    assert v["accent"] == "Aníl Kumar"
    assert v["uppercase"] == "ANIL KUMAR"
    assert v["middle_added"].startswith("Anil ") and v["middle_added"].endswith(". Kumar")
    assert name_variants("Anil R. Kumar")["middle_dropped"] == "Anil Kumar"
    assert name_variants("Plato") == {}


def test_title_variants():
    rng = random.Random(1)
    t = "Graph Neural Networks: A Review of Methods and Applications"
    assert corpus.title_variant("subtitle_dropped", t, rng) == "Graph Neural Networks"
    assert corpus.title_variant("subtitle_added", "Deep Sets", rng).startswith("Deep Sets: ")
    pre = corpus.title_variant("preprint_title", t, rng)
    assert len(pre.split()) == len(t.split()) - 1
    for _ in range(20):
        assert corpus.title_variant("casing_punct", t, rng) != t
    assert corpus.title_variant("missing_doi", t, rng) == t


def test_spike_factor_step_and_ramp():
    step = Spike("x", date(2026, 7, 1), 2, 6.0)
    assert [step.factor(date(2026, 7, d)) for d in (1, 2, 3)] == [6.0, 6.0, 1.0]
    ramp = Spike("x", date(2026, 7, 1), 4, 5.0, "ramp")
    assert [ramp.factor(date(2026, 7, d)) for d in (1, 4)] == [2.0, 5.0]
    assert ramp.factor(date(2026, 6, 30)) == 1.0


def test_keyword_bank_prefers_distinctive_words():
    bank = keyword_bank(
        {
            "genomics": ["Genome assembly pipelines", "Genome variant calling"],
            "nlp": ["Transformer language models", "Language model pretraining"],
        }
    )
    assert bank["genomics"][0] == "genome"
    assert "language" in bank["nlp"][:2]


def test_user_source_parser():
    raw = json.dumps(
        {
            "synthetic": True,
            "records": [
                {"source_id": "s1", "title": " A  title ", "doi": "https://doi.org/10.1000/X",
                 "authors": ["A. Kumar", "Rao, Priya"]}
            ],
        }
    ).encode()  # fmt: skip
    works, auths, refs = user.parse(raw)
    assert works[0]["title"] == "A title" and works[0]["doi"] == "10.1000/x"
    assert works[0]["is_synthetic"] is True
    assert [a["raw_name"] for a in auths] == ["A. Kumar", "Rao, Priya"] and refs == []


# ---------- end to end, small scale ----------

FIRST = ["Anil", "Priya", "Ravi", "Meena", "Arjun", "Kavya", "Suresh", "Lakshmi", "Vikram", "Divya"]
LAST = ["Kumar", "Rao", "Iyer", "Nair", "Shah"]
WORDS = [
    "graph",
    "genome",
    "policy",
    "market",
    "quantum",
    "language",
    "robot",
    "climate",
    "finance",
    "protein",
]
SMALL = Scale(
    per_school=dict.fromkeys(
        ("engineering", "management", "law", "biosciences", "natural-sciences", "arts"), 4
    ),
    sessions_per_day=15,
    start=date(2026, 9, 1),
    end=date(2026, 10, 31),
    spikes=(Spike("machine-learning", date(2026, 10, 12), 3, 5.0),),
    duplicates=6,
    variants=5,
    homonyms=2,
)


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    s = get_settings()
    store = get_store()
    for b in (s.bronze_bucket, s.silver_bucket):
        store.ensure_bucket(b)
        store.remove_all(b)
    now = datetime(2026, 8, 1, tzinfo=UTC)
    works, auths = [], []
    for i in range(30):
        sid = f"W{1000 + i}"
        w1, w2 = WORDS[i % 10], WORDS[(i * 3 + 1) % 10]
        works.append(
            work(
                source="openalex",
                source_id=sid,
                openalex_id=sid,
                doi=f"10.1000/p{i}",
                title=f"Scalable {w1} methods for {w2} analysis {i}",
                abstract=f"We present a study of {w1} and {w2}. " * 8,
                year=2020 + i % 5,
                cited_by_count=100 - i,
                bronze_key="openalex/fixture.json",
                fetched_at=now,
                content_hash=f"h{i}",
            )
        )
        for pos in range(2):
            k = (i * 2 + pos) % 50
            name = f"{FIRST[k % 10]} {LAST[k // 10]}"
            auths.append(authorship(sid, pos, name, f"A{k}") | {"source": "openalex"})
    with SessionLocal() as db:
        load.load_works(db, works, auths, Counts())
        db.commit()
        load.embed_missing(db)
    return store


def _truth(tmp_path) -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted(tmp_path.glob("*"))}


def test_generate_is_complete_deterministic_and_clearable(world, tmp_path):
    with SessionLocal() as db:
        before = state.corpus_stats(db)
        authors_before = db.scalar(select(func.count()).select_from(Author))
        out = run.generate(db, world, 7, SMALL, tmp_path / "gt", tmp_path / "fig")
        truth = _truth(tmp_path / "gt")

        assert out["members"] == 24 + 3  # members + 2 admins + the cold-start student
        assert out["posts"] > 0 and out["comments"] > 0 and out["events"] > 500
        assert set(truth) == {"README.md", "author_variants.csv", "duplicates.csv",
                              "spam_accounts.csv", "spikes.csv"}  # fmt: skip
        assert len(out["figures"]) == 3
        dups = list(csv.DictReader((tmp_path / "gt" / "duplicates.csv").open()))
        spam = list(csv.DictReader((tmp_path / "gt" / "spam_accounts.csv").open()))
        variants = list(csv.DictReader((tmp_path / "gt" / "author_variants.csv").open()))
        assert len(dups) == 6 and len(spam) == 8
        assert sum(v["variant_type"] == "homonym" for v in variants) == 2

        # every synthetic member is flagged and uses the demo domain
        users = db.execute(select(User.email, User.is_synthetic)).all()
        assert all(e.endswith("@" + DOMAIN) and s for e, s in users)
        # planted records went through ingestion: the exact-ID variant joined the real paper at
        # load, and the MinHash sweep in finalize merged the other variants into theirs
        on_real = dict(
            db.execute(
                select(PaperSource.source_id, ~Paper.is_synthetic)
                .join(Paper, Paper.id == PaperSource.paper_id)
                .where(PaperSource.source == "user", PaperSource.source_id.like("synth-dup-%"))
            ).all()
        )
        # the tiny test world has ~10-word abstracts, so only text-identical variants clear the
        # LSH threshold here; the real corpus is measured by `python -m delve.eval dedup`
        same_text = ("casing_punct", "missing_doi", "different_source_id")
        for d in dups:
            if d["variant_type"] in same_text:
                assert on_real[d["dup_paper_source_id"].split(":", 1)[1]], d
        # time order holds and nothing lands after the window
        assert not db.scalar(
            text(
                "select count(*) from comments c join posts p on p.id = c.post_id "
                "where c.created_at < p.created_at"
            )
        )
        end = datetime.combine(SMALL.end + timedelta(days=1), datetime.min.time(), UTC)
        assert db.scalar(select(func.max(Event.ts))) < end + timedelta(hours=6)
        # the seed corpus hash ignores synthetic plantings
        assert state.corpus_stats(db)["corpus_hash"] == before["corpus_hash"]

        again = run.generate(db, world, 7, SMALL, tmp_path / "gt", tmp_path / "fig")
        assert again["digest"] == out["digest"]
        assert _truth(tmp_path / "gt") == truth

        run.clear(db, world)
        for model in (User, Post, Event, Paper, PaperSource):
            assert not db.scalar(select(func.count()).select_from(model).where(model.is_synthetic))
        assert db.scalar(select(func.count()).select_from(Author)) == authors_before
        assert state.corpus_stats(db)["corpus_hash"] == before["corpus_hash"]
