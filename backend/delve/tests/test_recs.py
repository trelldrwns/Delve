"""F6 recommendations: FP-Growth rules, the nightly job, cold start, fresh saves, people."""

from sqlalchemy import select

from delve.db.models import PaperAlsoSaved, RecsCache
from delve.db.session import SessionLocal
from delve.ingest import load
from delve.recs import job
from delve.recs.rules import mine
from delve.tests.test_social import make_paper, member, topic_ids

TITLES = [
    "Graph neural networks for molecules",
    "Attention is all you need for graphs",
    "Message passing on citation graphs",
    "Deep learning for protein folding",
    "Convex optimisation for machine learning",
    "Spectral graph theory primer",
]


def test_rules_need_two_members_and_positive_lift():
    # two members save {1, 2}; a third saves {1, 2, 3}; {4} sits alone
    rules, itemsets = mine([{1, 2}, {1, 2}, {1, 2, 3}, {3, 4}])
    assert itemsets > 0
    one_two = [r for r in rules if r.antecedent == {1} and r.consequent == 2]
    assert one_two and one_two[0].confidence == 1.0 and one_two[0].lift > 1
    assert not [r for r in rules if r.consequent == 4]  # support 1 < 3 baskets
    assert mine([{1}]) == ([], 0)


def _corpus() -> list[str]:
    ids = [make_paper(t, f"10.1000/recs{i}") for i, t in enumerate(TITLES)]
    with SessionLocal() as db:
        load.embed_missing(db)
        load.assign_topics(db)
        db.commit()
    return ids


def _save(c, pid: str) -> None:
    assert c.post("/api/library/saves", json={"paper_id": pid}).status_code == 201


def test_job_cold_start_fresh_saves_and_people():
    p = _corpus()
    a, b, d, c = (member(n) for n in ("Asha Iyer", "Bala Rao", "Dev Nair", "Chitra Das"))
    for m in (a, b, d):
        for pid in p[:3]:
            _save(m, pid)
    _save(c, p[0])
    _save(c, p[1])
    f = member("Farah Khan")  # unrelated saves, so the {0, 1, 2} rules have lift > 1
    for pid in p[3:]:
        _save(f, pid)
    assert c.post(f"/api/users/{a.me['handle']}/follow").status_code in (200, 201, 204)

    with SessionLocal() as db:
        out = job.run(db)
        assert out["rules"] > 0 and out["members"] == 5
        row = db.get(RecsCache, (c.me["id"], "papers"))
        also = db.get(PaperAlsoSaved, p[0])
        assert row and also
        assert {i["id"] for i in also.items} >= {p[1], p[2]}
        assert also.method in ("fpgrowth", "mixed")
        computed = row.computed_at

    recs = c.get("/api/recs/papers").json()
    ids = [r["paper"]["id"] for r in recs]
    assert p[2] in ids and p[0] not in ids and p[1] not in ids
    assert all(r["reason"] for r in recs)

    # a fresh save makes the cache stale: recomputed online, the saved paper drops out
    _save(c, p[2])
    ids = [r["paper"]["id"] for r in c.get("/api/recs/papers").json()]
    assert p[2] not in ids
    with SessionLocal() as db:
        assert db.get(RecsCache, (c.me["id"], "papers")).computed_at > computed

    # brand-new member straight after onboarding: no cache, no saves, still recommendations
    e = member("Esha Pillai")
    r = e.post(
        "/api/onboarding",
        json={"role": "student", "school_slug": "engineering",
              "topic_ids": topic_ids("machine-learning", "graph-theory")},
    )  # fmt: skip
    assert r.status_code == 200, r.text
    cold = e.get("/api/recs/papers").json()
    assert cold and all(x["reason"] for x in cold)

    people = c.get("/api/recs/people").json()
    shown = {x["user"]["id"] for x in people}
    assert a.me["id"] not in shown and c.me["id"] not in shown  # followed and self left out
    assert all(x["reason"] for x in people)

    with SessionLocal() as db:  # the nightly job covers every member
        kinds = set(db.scalars(select(RecsCache.kind).where(RecsCache.user_id == b.me["id"])))
        assert kinds == {"papers", "posts", "people"}
