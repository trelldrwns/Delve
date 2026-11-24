"""F9: silver export, the DuckDB gold star schema, topic clusters and the admin dashboard API."""

import io

import pyarrow.parquet as pq
import pytest
from sqlalchemy import select

from delve.core.settings import get_settings
from delve.db.session import SessionLocal
from delve.ingest.bronze import get_store
from delve.tests.test_social import make_paper, member, post
from delve.tests.test_trends_spam import _admin
from delve.warehouse import build_gold, run


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "warehouse_path", str(tmp_path / "delve.duckdb"))
    return tmp_path


def _activity() -> tuple:
    """Asha (engineering) posts about a paper; Ravi (law) replies, upvotes, follows, and both
    save the paper: one interaction of each kind, all across two schools."""
    a, b = member("Asha Iyer"), member("Ravi Rao", school="law")
    pid = make_paper()
    p = post(a, type="paper_share", paper_ids=[pid])
    assert b.post(f"/api/posts/{p['id']}/comments", json={"body": "Nice"}).status_code == 201
    assert b.put(f"/api/votes/post/{p['id']}").status_code == 200
    assert b.post(f"/api/users/{a.me['handle']}/follow").status_code == 200
    for c in (a, b):
        r = c.post("/api/library/saves", json={"paper_id": pid, "note": "private thoughts"})
        assert r.status_code == 201, r.text
    return a, b, pid


def test_warehouse_builds_star_schema_and_never_exports_notes(warehouse):
    _activity()
    with SessionLocal() as db:
        info = run(db, get_store())
    gold = info["gold_rows"]
    assert gold["dim_school"] >= 2 and gold["fact_post"] == 1 and gold["fact_save"] == 2
    assert gold["bridge_post_paper"] == 1
    assert (warehouse / "delve.duckdb").exists() and (
        warehouse / "gold/fact_event.parquet"
    ).exists()

    con = build_gold.connect()
    kinds = dict(con.execute("select kind, count(*) from fact_interaction group by 1").fetchall())
    assert kinds == {"reply": 1, "upvote": 1, "follow": 1, "co_save": 2}  # co-save both ways
    one = lambda sql: con.execute(sql).fetchall()[0][0]  # noqa: E731
    assert (
        one("select count(*) from fact_interaction where actor_school_id = target_school_id") == 0
    )
    # the test paper has no topic, so its save events carry none
    assert one("select count(*) from fact_event where type = 'save' and topic_id is null") == 2
    con.close()

    raw = get_store().get(get_settings().silver_bucket, "saves/part-0.parquet")
    saves = pq.read_table(io.BytesIO(raw))
    assert "note" not in saves.column_names and saves.num_rows == 2


def test_mirror_fallback_builds_the_same_gold(warehouse):
    _activity()
    with SessionLocal() as db:
        first = run(db, get_store())
    second = build_gold.build(get_store(), mode="mirror")
    assert second["silver_read"] == "mirror"
    assert second["gold_rows"] == first["gold_rows"]


def test_dashboard_is_admin_only_and_drills_down_to_a_member(warehouse):
    a, b, _ = _activity()
    admin = _admin()
    assert admin.get("/api/admin/overview").status_code == 503  # not built yet
    with SessionLocal() as db:
        run(db, get_store())
    assert a.get("/api/admin/overview").status_code == 403

    o = admin.get("/api/admin/overview").json()
    kpi = {k["key"]: k["value"] for k in o["kpis"]}
    assert kpi["posts"] == 1 and kpi["saves"] == 2 and kpi["active_30d"] == 2

    col = admin.get("/api/admin/collaboration").json()
    names = [s["slug"] for s in col["schools"]]
    eng, law = names.index("engineering"), names.index("law")
    assert col["matrix"][law][eng] == 4 and col["matrix"][eng][law] == 1  # reply+vote+follow+save
    assert col["cross_share"] == 1.0
    assert admin.get("/api/admin/collaboration?kind=nope").status_code == 422

    uni = admin.get("/api/admin/drilldown").json()
    assert uni["level"] == "university" and {c["key"] for c in uni["children"]} >= {"law"}
    member_view = admin.get(f"/api/admin/drilldown?school=law&member={b.me['handle']}").json()
    assert member_view["level"] == "member"
    assert [c.get("member") for c in member_view["crumbs"]][-1] == b.me["handle"]
    assert {c["key"] for c in member_view["children"]} >= {"comment_create", "save"}
    assert admin.get("/api/admin/drilldown?school=nowhere").status_code == 404

    for page in ("topics", "library", "trends", "pipeline", "evaluation"):
        assert admin.get(f"/api/admin/{page}").status_code == 200, page
    lib = admin.get("/api/admin/library").json()
    assert lib["most_saved"][0]["saves"] == 2 and lib["most_discussed"][0]["comments"] == 1


def test_topic_clusters_cut_the_tree_and_score_silhouette():
    from delve.db.models import Topic
    from delve.tests.conftest import fake_embed
    from delve.warehouse import topic_clusters

    with SessionLocal() as db:
        for t in db.scalars(select(Topic)):  # no papers or posts: the name-embedding fallback
            t.embedding = fake_embed([t.name])[0]
        db.commit()
        cl = topic_clusters.cluster(db)
    n = len(cl["topics"])
    assert n > 10 and len(cl["linkage"]) == n - 1
    assert 2 <= cl["k_l1"] < cl["k_l2"] <= 16
    assert len({t["cluster_l1"] for t in cl["topics"]}) == cl["k_l1"]
    assert -1 <= cl["silhouette_l1"] <= 1 and str(cl["k_l1"]) in cl["scores"]
