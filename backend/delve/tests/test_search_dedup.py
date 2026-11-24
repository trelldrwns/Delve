"""F5: RRF, BM25, MinHash/LSH dedup, author entity resolution, PageRank, and /api/search."""

import uuid

import pytest
from sqlalchemy import func, select

from delve.db.models import Event, Paper, PaperSource, Save, User
from delve.db.session import SessionLocal
from delve.dedup import canonicalise, minhash
from delve.dedup.authors import Mention, cluster, exact_name, rule
from delve.dedup.names import initials_compatible, parse_name
from delve.graph import pagerank
from delve.search import service
from delve.search.bm25 import Bm25Index
from delve.search.fusion import fuse, rrf
from delve.tests.test_social import make_paper, member, post

# ---------- fusion and BM25 ----------


def test_rrf_sums_reciprocal_ranks():
    s = rrf(["a", "b"], ["b", "c"])
    assert s["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert s["a"] == pytest.approx(1 / 61) and s["c"] == pytest.approx(1 / 62)


def test_fuse_boost_reorders_but_never_adds():
    plain = fuse(["a", "b"], ["a", "b"])
    assert [h.id for h in plain] == ["a", "b"]
    boosted = fuse(["a", "b"], ["a", "b"], {"b": 1.0, "z": 1.0}, lam=0.01)
    assert [h.id for h in boosted] == ["b", "a"]  # b's boost outweighs a's rank gap
    e = boosted[0].explain()
    assert e["bm25_rank"] == 2 and e["dense_rank"] == 2 and e["boost"] == 1.0
    assert e["final"] == pytest.approx(e["rrf"] + 0.01)


def test_bm25_stems_and_restricts():
    ix = Bm25Index(["g", "v"], ["graph neural networks", "computer vision models"])
    assert [i for i, _ in ix.search("network graphs")] == ["g"]
    assert ix.search("network", allowed={"v"}) == []
    assert ix.search("zzz") == [] and Bm25Index([], []).search("graph") == []


# ---------- near-duplicates ----------


ABSTRACT = (
    "We revisit the global average pooling layer proposed in earlier work and shed light on how "
    "it explicitly enables a convolutional network to have remarkable localization ability "
    "despite being trained on image-level labels."
)


def rec(i, title, abstract=ABSTRACT,
        year=2016, names=("zhou",)):  # fmt: skip
    return minhash.Record(i, title, abstract, year, set(names))


def test_minhash_finds_variants_and_rejects_editions():
    base = "Learning Deep Features for Discriminative Localization"
    records = [
        rec(1, base),
        rec(2, base.upper() + "."),  # casing + punctuation
        rec(3, base + ": An Empirical Study"),  # subtitle added
        rec(4, "Cancer statistics, 2019", "Each year the society estimates new cases.", 2019),
        rec(5, "Cancer statistics, 2018", "Each year the society estimates new cases.", 2018),
        rec(6, base, year=2010),  # same text but years too far apart
    ]
    pairs = minhash.duplicate_pairs(records)
    assert set(pairs) == {(1, 2), (1, 3), (2, 3)}
    assert minhash.groups(pairs) == [{1, 2, 3}]


def test_title_sim_containment():
    assert (
        minhash.title_sim("Graph Theory and Networks", "Graph theory and networks: a survey") == 1
    )
    assert minhash.title_sim("Introduction to VLSI Design", "Overview of VLSI Design") < 0.7


def _paper(db, title, synthetic=False, saves=0):
    p = Paper(title=title, abstract="A study of attention for graphs " * 5, year=2024,
              is_synthetic=synthetic)  # fmt: skip
    db.add(p)
    db.flush()
    db.add(PaperSource(paper_id=p.id, source="user" if synthetic else "openalex",
                       source_id=str(uuid.uuid4()), is_synthetic=synthetic))  # fmt: skip
    return p


def test_sweep_keeps_the_real_record_and_moves_saves():
    a = member("Asha Iyer")
    with SessionLocal() as db:
        dup = _paper(db, "ATTENTION FOR GRAPHS!", synthetic=True)
        db.commit()
        real = _paper(db, "Attention for graphs")  # created later, still the keeper
        db.add(Save(user_id=uuid.UUID(a.me["id"]), paper_id=dup.id))
        db.commit()
        stats = canonicalise.sweep(db)
        assert stats["merged"] == 1
        db.refresh(dup), db.refresh(real)
        assert not dup.canonical and dup.merged_into == real.id and real.canonical
        assert db.scalar(select(func.count()).where(PaperSource.paper_id == real.id)) == 2
        assert db.scalar(select(Save.paper_id)) == real.id and real.save_count == 1
        assert canonicalise.sweep(db)["merged"] == 0  # idempotent


# ---------- author entity resolution ----------


def mention(src, sid, pos, raw, paper=None, hard=None, coauthors=()):
    return Mention(src, sid, pos, raw, parse_name(raw), paper, hard, None, frozenset(coauthors))


def test_name_parsing():
    assert parse_name("Kumar, Anil").full == "anil kumar"
    assert parse_name("Dr. Jyoti Rane").given == ("jyoti",)
    assert parse_name("ÁNIL KUMAR").block == "kumar a"
    assert initials_compatible(parse_name("A. Kumar"), parse_name("Anil Kumar"))
    assert not initials_compatible(parse_name("Amit Kumar"), parse_name("Anil Kumar"))


def test_resolution_links_variants_and_keeps_homonyms_apart():
    p1, p2, p3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    vecs = {p1: _unit(0), p2: _unit(0), p3: _unit(1)}  # p3 is in another field
    ms = [
        mention("openalex", "W1", 0, "Anil Kumar", p1, "openalex:A1", ["rao"]),
        mention("user", "u1", 0, "A. Kumar", p2, None, ["rao"]),  # variant, shared co-author
        mention("user", "u2", 0, "Anil Kumar", p3, None, ["mehta"]),  # homonym trap
        mention("openalex", "W2", 0, "Anil Kumar", p1, "openalex:A2", ["rao"]),  # other ID
    ]
    labels = cluster(ms, vecs, rule)
    assert labels[0] == labels[1]  # the variant joins A1
    assert labels[2] not in (labels[0], labels[3])  # the trap stays apart
    assert labels[0] != labels[3]  # two OpenAlex IDs never merge
    base = cluster(ms, vecs, exact_name)
    assert base[2] in (base[0], base[3]) and base[1] != base[0]  # the baseline's two mistakes


def _unit(i: int) -> list:
    import numpy as np

    v = np.zeros(384, dtype=np.float32)
    v[i] = 1
    return v


# ---------- PageRank ----------


def test_percentiles_share_ties():
    assert pagerank.percentiles({"a": 0.1, "b": 0.1, "c": 0.5}) == {"a": 0.25, "b": 0.25, "c": 1.0}


def test_pagerank_job_scores_papers_and_members():
    a, b = member("Asha Iyer"), member("Ravi Rao")
    a.post(f"/api/users/{b.me['handle']}/follow")
    with SessionLocal() as db:
        out = pagerank.run(db)
        assert out["member"]["edges"] == 1
        ravi = db.scalar(select(User).where(User.handle == b.me["handle"]))
        asha = db.scalar(select(User).where(User.handle == a.me["handle"]))
        assert ravi.pagerank > asha.pagerank and ravi.community_id == asha.community_id


# ---------- /api/search ----------


@pytest.fixture(autouse=True)
def _fresh_indexes(monkeypatch):
    monkeypatch.setattr(service, "CHECK_SECONDS", 0.0)
    service._cache.clear()


def test_search_four_panels_and_click_logging():
    c = member("Asha Iyer")
    pid = make_paper("Graph attention networks for molecules", "10.1000/gat")
    post(c, body="Anyone read the graph attention networks paper?")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.handle == c.me["handle"]))
        u.bio = "I work on graph attention networks"
        db.commit()
    r = c.get("/api/search", params={"q": "graph attention"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["papers"][0]["paper"]["id"] == pid
    assert d["papers"][0]["explain"]["bm25_rank"] == 1
    assert d["library"] == []  # nobody has saved it yet
    assert d["posts"] and d["people"][0]["person"]["user"]["handle"] == c.me["handle"]
    assert c.post("/api/library/saves", json={"paper_id": pid}).status_code == 201
    lib = c.get("/api/search", params={"q": "graph attention", "panel": "library"}).json()
    assert [h["paper"]["id"] for h in lib["library"]] == [pid] and lib["papers"] == []
    r = c.post("/api/search/click", json={"q": "graph attention", "panel": "papers",
                                          "entity_id": pid, "rank": 1})  # fmt: skip
    assert r.status_code == 204
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).where(Event.type == "search")) == 2
        click = db.scalar(select(Event).where(Event.type == "search_click"))
        assert click.meta == {"rank": 1, "panel": "papers"} and click.query == "graph attention"


def test_search_doi_is_an_exact_lookup():
    c = member("Asha Iyer")
    pid = make_paper("Graph attention networks", "10.1000/gat")
    d = c.get("/api/search", params={"q": "https://doi.org/10.1000/GAT"}).json()
    assert [h["paper"]["id"] for h in d["papers"]] == [pid]
    assert d["papers"][0]["explain"]["exact"] is True


def test_search_needs_a_query():
    c = member("Asha Iyer")
    assert c.get("/api/search", params={"q": "  "}).status_code == 422
