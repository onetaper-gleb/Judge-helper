import pytest

from judge_helper import create_app


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-key-never-use-in-production",
        "DATABASE": str(tmp_path / "test.sqlite"),
    })


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def csrf():
    def headers(client):
        return {"X-CSRF-Token": client.get("/api/session").json["csrf_token"]}
    return headers


@pytest.fixture
def user(client, csrf):
    credentials = {"email": "judge@example.org", "password": "StrongPass123"}
    response = client.post("/auth/register", json=credentials, headers=csrf(client))
    assert response.status_code == 201, response.json
    current = client.get("/api/session").json["user"]
    return {**current, **credentials}


@pytest.fixture
def auth_client(client, user):
    return client
