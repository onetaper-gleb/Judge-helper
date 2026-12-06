"""Authentication acceptance, validation, and security regression checks (24 tests)."""

from werkzeug.security import check_password_hash

from judge_helper.auth import LOCK_SECONDS, login_required
from judge_helper.db import get_db


EMAIL = "judge@example.com"
PASSWORD = "StrongPass123"


def register(client, csrf, **overrides):
    data = {"email": EMAIL, "password": PASSWORD, **overrides}
    return client.post("/auth/register", json=data, headers=csrf(client))


def login(client, csrf, **overrides):
    data = {"email": EMAIL, "password": PASSWORD, **overrides}
    return client.post("/auth/login", json=data, headers=csrf(client))


def logout(client, csrf):
    return client.post("/auth/logout", json={}, headers=csrf(client))


def test_registration_creates_account_and_logs_in(client, csrf):
    response = register(client, csrf)
    assert response.status_code == 201
    assert response.json["email"] == EMAIL
    assert client.get("/auth/me").json["id"] == response.json["id"]


def test_registration_normalizes_email(client, csrf):
    response = register(client, csrf, email="  Judge@Example.COM  ")
    assert response.status_code == 201
    assert response.json["email"] == EMAIL


def test_password_stored_as_hash_and_never_returned(app, client, csrf):
    response = register(client, csrf)
    with app.app_context():
        stored = get_db().execute("SELECT password_hash FROM users WHERE email=?", (EMAIL,)).fetchone()[0]
    assert stored != PASSWORD
    assert check_password_hash(stored, PASSWORD)
    assert "password" not in response.json
    assert "password_hash" not in client.get("/auth/me").json


def test_duplicate_email_is_case_insensitive(client, csrf):
    assert register(client, csrf).status_code == 201
    assert register(client, csrf, email="JUDGE@EXAMPLE.COM").status_code == 409


def test_invalid_emails_rejected(client, csrf):
    for email in ("", "plain", "a@", "@example.com", "a@localhost", "a..b@example.com", ".a@example.com", "a@-example.com", "x" * 65 + "@example.com"):
        assert register(client, csrf, email=email).status_code == 400, email


def test_missing_credentials_rejected(client, csrf):
    for data in ({}, {"email": EMAIL}, {"password": PASSWORD}):
        response = client.post("/auth/register", json=data, headers=csrf(client))
        assert response.status_code == 400


def test_password_equivalence_classes(client, csrf):
    for password in ("Short1Aa", "alllowercase123", "ALLUPPERCASE123", "NoDigitsHere"):
        assert register(client, csrf, password=password).status_code == 400
    assert register(client, csrf, password="Abcdefghi1").status_code == 201


def test_maximum_password_length_accepted(client, csrf):
    password = "Aa1" + "x" * 125
    assert register(client, csrf, password=password).status_code == 201
    logout(client, csrf)
    assert login(client, csrf, password=password).status_code == 200


def test_overlong_password_rejected(client, csrf):
    assert register(client, csrf, password="Aa1" + "x" * 126).status_code == 400
    assert login(client, csrf, password="Aa1" + "x" * 126).status_code == 400


def test_non_string_credentials_rejected(client, csrf):
    invalid = (
        {"email": 12, "password": PASSWORD},
        {"email": EMAIL, "password": [PASSWORD]},
        {"email": None, "password": None},
        {"email": EMAIL, "password": "StrongPass123\ud800"},
        {"email": "broken\ud800@example.com", "password": PASSWORD},
    )
    for data in invalid:
        for endpoint in ("/auth/register", "/auth/login"):
            assert client.post(endpoint, json=data, headers=csrf(client)).status_code == 400


def test_login_succeeds_after_logout(client, csrf):
    register(client, csrf)
    logout(client, csrf)
    assert client.get("/auth/me").status_code == 401
    response = login(client, csrf)
    assert response.status_code == 200
    assert response.json["email"] == EMAIL


def test_wrong_password_does_not_authenticate(client, csrf):
    register(client, csrf)
    logout(client, csrf)
    assert login(client, csrf, password="WrongPass123").status_code == 401
    assert client.get("/auth/me").status_code == 401


def test_unknown_and_wrong_password_share_error(client, csrf):
    register(client, csrf)
    logout(client, csrf)
    wrong = login(client, csrf, password="WrongPass123")
    unknown = login(client, csrf, email="missing@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json == unknown.json


def test_login_normalizes_email(client, csrf):
    register(client, csrf)
    logout(client, csrf)
    assert login(client, csrf, email=" JUDGE@Example.com ").status_code == 200


def test_me_requires_authentication(client):
    response = client.get("/auth/me")
    assert response.status_code == 401
    assert "error" in response.json


def test_logout_clears_identity(client, csrf):
    register(client, csrf)
    assert logout(client, csrf).status_code == 200
    with client.session_transaction() as signed_session:
        assert "user_id" not in signed_session
    assert client.get("/auth/me").status_code == 401


def test_login_required_preserves_view_and_protects_it(app, client, csrf):
    @login_required
    def private_view():
        return {"private": True}

    assert private_view.__name__ == "private_view"
    app.add_url_rule("/test-private", view_func=private_view)
    assert client.get("/test-private").status_code == 401
    register(client, csrf)
    assert client.get("/test-private").json == {"private": True}


def test_stale_session_cannot_authenticate(client):
    with client.session_transaction() as signed_session:
        signed_session["user_id"] = 999999
    assert client.get("/auth/me").status_code == 401
    with client.session_transaction() as signed_session:
        assert "user_id" not in signed_session


def test_five_failed_attempts_lock_next_login(client, csrf):
    register(client, csrf)
    logout(client, csrf)
    for _ in range(5):
        assert login(client, csrf, password="WrongPass123").status_code == 401
    locked = login(client, csrf)
    assert locked.status_code == 429
    assert int(locked.headers["Retry-After"]) > 0


def test_expired_lock_allows_login(app, client, csrf, monkeypatch):
    monkeypatch.setattr("judge_helper.auth.time.time", lambda: 1000.0)
    register(client, csrf)
    logout(client, csrf)
    for _ in range(5):
        login(client, csrf, password="WrongPass123")
    monkeypatch.setattr("judge_helper.auth.time.time", lambda: 1000.0 + LOCK_SECONDS + 1)
    assert login(client, csrf).status_code == 200


def test_successful_login_clears_failed_attempts(app, client, csrf):
    register(client, csrf)
    logout(client, csrf)
    login(client, csrf, password="WrongPass123")
    assert login(client, csrf).status_code == 200
    with app.app_context():
        assert get_db().execute("SELECT * FROM login_attempts WHERE email=?", (EMAIL,)).fetchone() is None


def test_sessions_do_not_leak_between_clients(app, client, csrf):
    register(client, csrf)
    other = app.test_client()
    assert client.get("/auth/me").status_code == 200
    assert other.get("/auth/me").status_code == 401


def test_registration_rejects_missing_csrf(client):
    response = client.post("/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code in (400, 403)
    # Regression BUG-003: non-ASCII input must be rejected, not crash compare_digest.
    assert client.get("/api/session").status_code == 200
    response = client.post(
        "/auth/register", json={"email": EMAIL, "password": PASSWORD},
        headers={"X-CSRF-Token": "é"},
    )
    assert response.status_code == 403
    assert client.get("/auth/me").status_code == 401


def test_malformed_json_is_validation_error(client, csrf):
    headers = {**csrf(client), "Content-Type": "application/json"}
    for body in ('{"email":', '[1,2]', 'null', '"string"'):
        response = client.post("/auth/register", data=body, headers=headers)
        assert response.status_code == 400
