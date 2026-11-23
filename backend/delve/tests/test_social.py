"""F1-F3 API: onboarding, follows, posts and threads, votes, feeds, library, notifications."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from delve.api.posts import diversify
from delve.db.models import Event, Paper, PaperSource, Post, Topic
from delve.db.session import SessionLocal
from delve.ingest import resolver
from delve.ingest.sources.user import parse_page
from delve.main import app

PW = "correct horse battery"


def member(name: str, school: str = "engineering", role: str = "student") -> TestClient:
    c = TestClient(app)
    email = f"{name.lower().replace(' ', '.')}@chanakya.edu.in"
    r = c.post(
        "/api/auth/register",
        json={"email": email, "password": PW, "name": name, "role": role, "school_slug": school},
    )
    assert r.status_code == 201, r.text
    c.me = r.json()
    return c


def topic_ids(*slugs: str) -> list[str]:
    with SessionLocal() as db:
        return [str(db.scalar(select(Topic.id).where(Topic.slug == s))) for s in slugs]


def make_paper(title="Attention for graphs", doi="10.1000/graphs") -> str:
    with SessionLocal() as db:
        p = Paper(title=title, abstract="We study graphs.", year=2024, doi=doi)
        db.add(p)
        db.flush()
        db.add(PaperSource(paper_id=p.id, source="openalex", source_id=f"W{abs(hash(doi))}"))
        db.commit()
        return str(p.id)


def events(type_: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).where(Event.type == type_)) or 0


def post(c: TestClient, **kw) -> dict:
    body = {
        "type": "discussion",
        "body": "Hello **commons**",
        "topic_ids": topic_ids("graph-theory"),
    }
    r = c.post("/api/posts", json={**body, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_onboarding_requires_school_then_seeds_interests_and_follows():
    a = member("Asha Iyer")
    c = TestClient(app)
    r = c.post(
        "/api/auth/register",
        json={"email": "no.school@chanakya.edu.in", "password": PW, "name": "No School",
              "role": "student"},
    )  # fmt: skip
    assert r.status_code == 201
    assert c.post("/api/onboarding", json={}).status_code == 422  # school step is required
    t = topic_ids("machine-learning", "graph-theory")
    r = c.post(
        "/api/onboarding",
        json={"role": "researcher", "school_slug": "engineering", "topic_ids": t,
              "follow_topic_ids": t[:1], "follow_user_ids": [a.me["id"]]},
    )  # fmt: skip
    assert r.status_code == 200, r.text
    prof = r.json()
    assert prof["user"]["role"] == "researcher" and prof["following"] == 1
    assert {x["slug"] for x in prof["topics"]} == {"machine-learning", "graph-theory"}
    assert c.get("/api/auth/me").json()["onboarded_at"]
    # the followed member got a notification; suggestions now include them as followed
    assert a.get("/api/notifications/unread-count").json()["unread"] == 1
    people = c.get("/api/onboarding/suggestions").json()["people"]
    assert any(p["user"]["id"] == a.me["id"] and p["is_following"] for p in people)


def test_follow_unfollow_and_profile_counts():
    a, b = member("Asha Iyer"), member("Bala Rao", school="law")
    assert a.post("/api/users/balarao/follow").json() == {"following": True, "followers": 1}
    assert a.post("/api/users/balarao/follow").json()["followers"] == 1  # idempotent
    assert a.post("/api/users/ashaiyer/follow").status_code == 400
    prof = b.get("/api/users/ashaiyer").json()
    assert prof["following"] == 1 and not prof["is_me"]
    assert a.delete("/api/users/balarao/follow").json() == {"following": False, "followers": 0}
    assert events("follow") == 1 and events("view_profile") == 1
    r = a.patch("/api/users/me", json={"bio": "Graphs.", "links": ["https://example.org"]})
    assert r.json()["bio"] == "Graphs." and r.json()["links"] == ["https://example.org"]
    assert a.patch("/api/users/me", json={"links": ["javascript:alert(1)"]}).status_code == 422


def test_topic_follow_and_list():
    a = member("Asha Iyer")
    assert a.post("/api/topics/graph-theory/follow").json() == {"followed": True, "followers": 1}
    topics = {t["slug"]: t for t in a.get("/api/topics").json()}
    assert topics["graph-theory"]["followed"] and topics["genomics"]["school_slug"] == "biosciences"
    assert a.get("/api/topics/nope").status_code == 404


def test_post_thread_votes_resolve_and_notifications():
    asker, helper = member("Asha Iyer"), member("Bala Rao")
    q = post(asker, type="question", title="Which graph library?", body="Need advice.")
    assert post_status(asker, type="question", body="no title") == 422
    pid = q["id"]
    c1 = helper.post(f"/api/posts/{pid}/comments", json={"body": "Try NetworkX."}).json()
    c2 = asker.post(
        f"/api/posts/{pid}/comments", json={"body": "Thanks!", "parent_id": c1["id"]}
    ).json()
    assert c2["parent_id"] == c1["id"]

    # upvotes are idempotent and counted
    assert helper.put(f"/api/votes/post/{pid}").json() == {"voted": True, "count": 1}
    assert helper.put(f"/api/votes/post/{pid}").json() == {"voted": True, "count": 1}
    assert asker.put(f"/api/votes/comment/{c1['id']}").json()["count"] == 1

    # only the asker resolves
    assert (
        helper.post(f"/api/posts/{pid}/resolve", json={"comment_id": c1["id"]}).status_code == 403
    )
    r = asker.post(f"/api/posts/{pid}/resolve", json={"comment_id": c1["id"]}).json()
    assert r["is_resolved"] and r["resolved_comment_id"] == c1["id"]

    detail = helper.get(f"/api/posts/{pid}").json()
    assert detail["post"]["comment_count"] == 2 and detail["post"]["voted"]
    assert len(detail["comments"]) == 2 and not detail["can_resolve"]

    # notifications: asker got reply + upvote; helper got a reply, an upvote and the answer
    types = {n["type"] for n in asker.get("/api/notifications").json()["items"]}
    assert types == {"reply", "upvote_post"}
    types = {n["type"] for n in helper.get("/api/notifications").json()["items"]}
    assert types == {"reply_comment", "upvote_comment", "answer"}
    assert helper.post("/api/notifications/read", json={}).json() == {"unread": 0}

    # deleting the answer deletes its reply too and un-resolves the question
    assert helper.delete(f"/api/comments/{c1['id']}").status_code == 204
    after = asker.get(f"/api/posts/{pid}").json()
    assert after["post"]["comment_count"] == 0 and not after["post"]["is_resolved"]
    assert events("post_create") == 1 and events("comment_create") == 2
    assert events("upvote") == 2 and events("view_post") == 2

    assert helper.delete(f"/api/posts/{pid}").status_code == 403
    assert asker.delete(f"/api/posts/{pid}").status_code == 204
    assert asker.get(f"/api/posts/{pid}").status_code == 404


def post_status(c: TestClient, **kw) -> int:
    body = {"type": "discussion", "body": "x", "topic_ids": topic_ids("graph-theory")}
    return c.post("/api/posts", json={**body, **kw}).status_code


def test_paper_share_needs_attachment_and_returns_card():
    a = member("Asha Iyer")
    assert post_status(a, type="paper_share") == 422
    pid = make_paper()
    p = post(a, type="paper_share", paper_ids=[pid])
    assert p["attachments"][0]["id"] == pid and p["attachments"][0]["sources"] == ["openalex"]


def _age(post_id: str, hours: float) -> None:
    with SessionLocal() as db:
        db.get(Post, uuid.UUID(post_id)).created_at = datetime.now(UTC) - timedelta(hours=hours)
        db.commit()


def test_commons_sorts_and_filters():
    a, b = member("Asha Iyer"), member("Bala Rao", school="law")
    old_hot = post(a, body="old but loved")
    _age(old_hot["id"], 30)
    new = post(b, body="brand new", topic_ids=topic_ids("constitutional-law"))
    q = post(a, type="question", title="Open question?")
    for c in (a, b):
        c.put(f"/api/votes/post/{old_hot['id']}")

    def ids(**params):
        return [p["id"] for p in a.get("/api/commons", params=params).json()["items"]]

    assert ids(sort="new")[0] == q["id"]
    assert ids(sort="top", window="all")[0] == old_hot["id"]
    assert ids(sort="unanswered") == [q["id"]]
    assert ids(sort="new", school="law") == [new["id"]]
    assert ids(sort="new", topic="constitutional-law") == [new["id"]]
    assert ids(sort="new", type="question") == [q["id"]]
    assert a.get("/api/commons", params={"cursor": "x"}).status_code == 400


def test_feed_following_and_for_you():
    me, friend, other = member("Asha Iyer"), member("Bala Rao"), member("Chitra Das")
    assert me.get("/api/feed").json()["items"] == []  # no follows, no interests: empty state
    me.post("/api/users/balarao/follow")
    f = post(friend, body="from a friend", topic_ids=topic_ids("genomics"))
    t = post(other, body="on a followed topic", topic_ids=topic_ids("graph-theory"))
    post(other, body="unrelated", topic_ids=topic_ids("genomics"))
    following = [p["id"] for p in me.get("/api/feed?tab=following").json()["items"]]
    assert following == [f["id"]]
    me.post("/api/topics/graph-theory/follow")
    foryou = [p["id"] for p in me.get("/api/feed").json()["items"]]
    assert set(foryou) == {f["id"], t["id"]}


def test_diversify_caps_runs_per_author():
    class P:
        def __init__(self, a):
            self.author_id = a

    ranked = [P("x"), P("x"), P("x"), P("x"), P("y"), P("z")]
    assert [p.author_id for p in diversify(ranked)] == ["x", "x", "y", "x", "x", "z"]


def test_library_saves_collections_notes_and_chanakya():
    a, b = member("Asha Iyer"), member("Bala Rao", school="law")
    pid = make_paper()
    s = a.post("/api/library/saves", json={"paper_id": pid, "note": "read §3"}).json()
    assert s["note"] == "read §3" and s["paper"]["saved"] and s["paper"]["save_count"] == 1
    a.post("/api/library/saves", json={"paper_id": pid})  # idempotent
    col = a.post("/api/library/collections", json={"name": "Reading group", "is_private": False})
    cid = col.json()["id"]
    filed = a.post("/api/library/saves", json={"paper_id": pid, "collection_id": cid}).json()
    assert filed["collection_ids"] == [cid]
    a.patch(f"/api/library/saves/{filed['save_id']}", json={"note": "for Friday"})
    assert len(a.get("/api/library/saves").json()["items"]) == 1  # one paper, two rows

    # a public collection is visible to others, but notes never are
    seen = b.get(f"/api/library/collections/{cid}").json()
    assert seen["items"][0]["note"] is None and not seen["is_mine"]
    assert a.get(f"/api/library/collections/{cid}").json()["items"][0]["note"] == "for Friday"
    assert b.get("/api/users/ashaiyer/collections").json()[0]["item_count"] == 1
    a.patch(f"/api/library/collections/{cid}", json={"is_private": True})
    assert b.get(f"/api/library/collections/{cid}").status_code == 404
    assert b.get("/api/users/ashaiyer/collections").json() == []

    b.post("/api/library/saves", json={"paper_id": pid})
    lib = a.get("/api/library/chanakya").json()["items"]
    assert lib[0]["saved_by"] == 2 and lib[0]["paper"]["save_count"] == 2
    assert a.get("/api/library/chanakya?school=law").json()["items"][0]["saved_by"] == 1

    # leaving the collection keeps the paper in Saved; deleting the collection too
    a.delete(f"/api/library/papers/{pid}?collection_id={cid}")
    assert len(a.get("/api/library/saves").json()["items"]) == 1
    a.delete(f"/api/library/collections/{cid}")
    assert len(a.get("/api/library/saves").json()["items"]) == 1
    a.delete(f"/api/library/papers/{pid}")
    assert a.get("/api/library/saves").json()["items"] == []
    assert events("save") == 2 and events("unsave") == 1


def test_paper_detail_and_merged_redirect():
    a = member("Asha Iyer")
    pid = make_paper()
    with SessionLocal() as db:
        dup = Paper(title="dup", merged_into=uuid.UUID(pid), canonical=False)
        db.add(dup)
        db.commit()
        dup_id = str(dup.id)
    d = a.get(f"/api/papers/{dup_id}").json()
    assert d["card"]["id"] == pid and d["sources"][0]["source"] == "openalex"
    assert d["my_save"] is None and d["cites"] == [] and d["also_saved"] == []
    assert events("view_paper") == 1


def test_resolver_finds_existing_doi_without_network():
    a = member("Asha Iyer")
    pid = make_paper(doi="10.1000/known")
    r = a.post("/api/library/resolve", json={"input": "https://doi.org/10.1000/KNOWN"})
    assert r.status_code == 200 and r.json()["id"] == pid
    r = a.post("/api/library/resolve", json={"input": "not an identifier"})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "url", ["http://localhost:8000/x", "http://127.0.0.1/", "http://10.0.0.5/", "ftp://x.org/a"]
)
def test_resolver_refuses_private_urls(url):
    with pytest.raises(resolver.ResolveError):
        resolver._public_host(url)


def test_parse_page_reads_opengraph_only():
    html = b"""<html><head><title>Fallback</title>
    <meta property="og:title" content="A study of graphs">
    <meta name="description" content="Short summary.">
    <meta property="og:site_name" content="Example Lab">
    <meta property="article:published_time" content="2025-03-01T10:00:00Z">
    </head><body>Long body text that must not be stored.</body></html>"""
    works, auths, refs = parse_page(html, "https://example.org/post")
    w = works[0]
    assert (w["title"], w["abstract"], w["venue"], w["year"], w["kind"]) == (
        "A study of graphs", "Short summary.", "Example Lab", 2025, "link",
    )  # fmt: skip
    assert w["source_id"] == "https://example.org/post" and auths == [] and refs == []
