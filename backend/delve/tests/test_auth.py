from sqlalchemy import func, select

from delve.core.security import hash_password
from delve.db.models import School, Topic, User
from delve.db.session import SessionLocal

PW = "correct horse battery"


def register(client, email="ananya@chanakya.edu.in", name="Ananya Rao", role="student", **extra):
    return client.post(
        "/api/auth/register",
        json={"email": email, "password": PW, "name": name, "role": role, **extra},
    )


def test_reference_data_seeded():
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(School)) == 6
        assert db.scalar(select(func.count()).select_from(Topic)) >= 30


def test_register_sets_cookies_and_me_works(client):
    res = register(client, school_slug="law")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["handle"] == "ananyarao" and body["role"] == "student" and body["school_id"]
    assert "password_hash" not in body
    assert {"delve_access", "delve_refresh"} <= set(res.cookies.keys())
    assert client.get("/api/auth/me").json()["email"] == "ananya@chanakya.edu.in"


def test_password_is_hashed_with_argon2(client):
    register(client)
    with SessionLocal() as db:
        stored = db.scalar(select(User.password_hash))
    assert stored.startswith("$argon2") and PW not in stored


def test_duplicate_email_is_409_case_insensitive(client):
    register(client)
    res = register(client, email="ANANYA@chanakya.edu.in")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "conflict"


def test_handles_are_unique(client):
    register(client)
    res = register(client, email="other@chanakya.edu.in")
    assert res.json()["handle"] == "ananyarao2"


def test_cannot_self_register_as_admin(client):
    res = register(client, role="admin")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid"


def test_validation_errors_use_error_shape(client):
    res = client.post("/api/auth/register", json={"email": "nope", "password": "x"})
    assert res.status_code == 422
    assert set(res.json()["error"]) == {"code", "message"}


def test_login_logout_and_wrong_password(client):
    register(client)
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    bad = client.post(
        "/api/auth/login", json={"email": "ananya@chanakya.edu.in", "password": "wrong"}
    )
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "unauthenticated"
    ok = client.post("/api/auth/login", json={"email": "Ananya@Chanakya.edu.in", "password": PW})
    assert ok.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_refresh_issues_new_access_token(client):
    register(client)
    client.cookies.delete("delve_access")
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_access_token_is_not_a_refresh_token(client):
    register(client)
    access = client.cookies.get("delve_access")
    client.cookies.clear()
    client.cookies.set("delve_refresh", access, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401


def test_login_is_rate_limited(client):
    register(client)
    codes = [
        client.post(
            "/api/auth/login", json={"email": "ananya@chanakya.edu.in", "password": "x"}
        ).status_code
        for _ in range(10)
    ]
    assert codes[:8] == [401] * 8 and codes[8:] == [429, 429]


def test_admin_routes_are_forbidden_for_non_admins(client):
    assert client.get("/api/admin/ping").status_code == 401
    register(client)
    assert client.get("/api/admin/ping").status_code == 403
    with SessionLocal() as db:
        db.add(User(email="admin@chanakya.edu.in", password_hash=hash_password(PW), name="Admin",
                    handle="admin", role="admin"))  # fmt: skip
        db.commit()
    client.post("/api/auth/login", json={"email": "admin@chanakya.edu.in", "password": PW})
    assert client.get("/api/admin/ping").status_code == 200
