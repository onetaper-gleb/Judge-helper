"""Domain boundaries, persistence, isolation and ranking regression checks."""

import pytest

from judge_helper.competition import calculate_total, score_value
from judge_helper.db import get_db


def add(client, csrf, **fields):
    data = {"first_name": "Анна", "last_name": "Иванова", "category": "Дети", **fields}
    response = client.post("/api/participants", json=data, headers=csrf(client))
    assert response.status_code == 201, response.get_json()
    return response.get_json()["participant"]


def score(client, csrf, participant, technique=8, artistry=9):
    response = client.put(
        f"/api/participants/{participant['id']}/score",
        json={"technique": technique, "artistry": artistry}, headers=csrf(client),
    )
    assert response.status_code == 200, response.get_json()
    return response.get_json()["participant"]


def test_score_lower_boundary():
    assert score_value(0) == 0
    assert score_value("0.00") == 0


def test_score_upper_boundary():
    assert score_value(10) == 1000
    assert score_value("10.00") == 1000


def test_score_exact_hundredths():
    assert score_value(8.29) == 829
    assert score_value("0.01") == 1


def test_total_rounds_halves_up():
    assert calculate_total(800, 801) == 8.01
    assert calculate_total(1000, 0) == 5.0
    assert calculate_total(0, 0) == 0.0


def test_score_rejects_outside_and_non_numeric_values():
    for value in (-0.01, 10.01, "1.001", True, None, {}, [], float("nan"), float("inf"), "1e1", ""):
        with pytest.raises(ValueError):
            score_value(value)


def test_participant_list_starts_empty(auth_client):
    assert auth_client.get("/api/participants").get_json() == {"participants": []}


def test_add_participant_trims_fields(auth_client, csrf):
    participant = add(auth_client, csrf, first_name="  Анна  ", last_name=" Иванова ", comment=" Тест ")
    assert participant["first_name"] == "Анна"
    assert participant["last_name"] == "Иванова"
    assert participant["comment"] == "Тест"
    assert participant["total"] is None
    assert auth_client.get("/api/participants").get_json()["participants"] == [participant]


def test_all_categories_accepted(auth_client, csrf):
    for category in ("Дети", "Юниоры", "Взрослые", "Ветераны"):
        assert add(auth_client, csrf, category=category)["category"] == category


def test_participant_required_fields(auth_client, csrf):
    for data in ({}, {"first_name": "Анна"}, {"first_name": "Анна", "last_name": "Иванова"}, []):
        assert auth_client.post("/api/participants", json=data, headers=csrf(auth_client)).status_code == 400
    assert auth_client.get("/api/participants").get_json()["participants"] == []


def test_participant_name_boundaries(auth_client, csrf):
    assert len(add(auth_client, csrf, first_name="Я" * 80)["first_name"]) == 80
    for value in ("", "   ", "Я" * 81, 123, None, "\u0000", "Ан\u001fна"):
        response = auth_client.post("/api/participants", json={"first_name": value, "last_name": "Иванова", "category": "Дети"}, headers=csrf(auth_client))
        assert response.status_code == 400


def test_unknown_category_rejected(auth_client, csrf):
    response = auth_client.post("/api/participants", json={"first_name": "Анна", "last_name": "Иванова", "category": "Профессионалы"}, headers=csrf(auth_client))
    assert response.status_code == 400


def test_comment_boundaries(auth_client, csrf):
    assert len(add(auth_client, csrf, comment="А" * 1000)["comment"]) == 1000
    for comment in ("А" * 1001, None, 123, "\u0000", "Текст\u001f"):
        response = auth_client.post("/api/participants", json={"first_name": "Анна", "last_name": "Иванова", "category": "Дети", "comment": comment}, headers=csrf(auth_client))
        assert response.status_code == 400


def test_patch_preserves_unspecified_fields(auth_client, csrf):
    participant = add(auth_client, csrf)
    response = auth_client.patch(f"/api/participants/{participant['id']}", json={"comment": "Новый комментарий"}, headers=csrf(auth_client))
    assert response.status_code == 200
    updated = response.get_json()["participant"]
    assert updated["first_name"] == participant["first_name"]
    assert updated["comment"] == "Новый комментарий"


def test_invalid_patch_does_not_partially_update(auth_client, csrf):
    participant = add(auth_client, csrf)
    response = auth_client.patch(f"/api/participants/{participant['id']}", json={"first_name": "Вера", "category": ""}, headers=csrf(auth_client))
    assert response.status_code == 400
    assert auth_client.get("/api/participants").get_json()["participants"] == [participant]


def test_delete_removes_participant_and_score(auth_client, csrf, app):
    participant = add(auth_client, csrf)
    score(auth_client, csrf, participant)
    assert auth_client.delete(f"/api/participants/{participant['id']}", headers=csrf(auth_client)).status_code == 204
    assert auth_client.get("/api/results").get_json()["results"] == []
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM scores").fetchone()[0] == 0


def test_missing_participant_returns_404(auth_client, csrf):
    for participant_id in (0, 999, 2**63, 99999999999999999999999999):
        path = f"/api/participants/{participant_id}"
        assert auth_client.patch(path, json={"comment": "x"}, headers=csrf(auth_client)).status_code == 404
        assert auth_client.delete(path, headers=csrf(auth_client)).status_code == 404
        assert auth_client.put(path + "/score", json={"technique": 5, "artistry": 5}, headers=csrf(auth_client)).status_code == 404


def test_score_endpoint_accepts_inclusive_boundaries(auth_client, csrf):
    participant = add(auth_client, csrf)
    updated = score(auth_client, csrf, participant, 0, 10)
    assert updated["technique"] == 0
    assert updated["artistry"] == 10
    assert updated["total"] == 5


def test_rescore_replaces_without_duplicate(auth_client, csrf, app):
    participant = add(auth_client, csrf)
    score(auth_client, csrf, participant, 1, 1)
    updated = score(auth_client, csrf, participant, 9, 9)
    assert updated["total"] == 9
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM scores").fetchone()[0] == 1


def test_invalid_score_preserves_existing_score(auth_client, csrf):
    participant = add(auth_client, csrf)
    score(auth_client, csrf, participant, 8, 8)
    for data in ({"technique": 11, "artistry": 5}, {"technique": 8}, {"technique": True, "artistry": 8}, {"technique": 0.001, "artistry": 8}):
        assert auth_client.put(f"/api/participants/{participant['id']}/score", json=data, headers=csrf(auth_client)).status_code == 400
    assert auth_client.get("/api/results").get_json()["results"][0]["total"] == 8


def test_results_exclude_unscored_and_sort_descending(auth_client, csrf):
    add(auth_client, csrf, last_name="Без оценки")
    first = add(auth_client, csrf, last_name="Первый")
    second = add(auth_client, csrf, last_name="Второй")
    score(auth_client, csrf, first, 5, 5)
    score(auth_client, csrf, second, 9, 9)
    results = auth_client.get("/api/results").get_json()["results"]
    assert [item["id"] for item in results] == [second["id"], first["id"]]
    assert [item["rank"] for item in results] == [1, 2]


def test_category_filter_and_independent_ranks(auth_client, csrf):
    child = add(auth_client, csrf)
    adult = add(auth_client, csrf, category="Взрослые")
    score(auth_client, csrf, child, 3, 3)
    score(auth_client, csrf, adult, 9, 9)
    assert [item["rank"] for item in auth_client.get("/api/results").get_json()["results"]] == [1, 1]
    filtered = auth_client.get("/api/results", query_string={"category": "Дети"}).get_json()["results"]
    assert [item["id"] for item in filtered] == [child["id"]]
    assert auth_client.get("/api/results?category=invalid").status_code == 400
    assert auth_client.get("/api/results?sort=invalid").status_code == 400


def test_ties_use_competition_ranking_and_stable_names(auth_client, csrf):
    participants = [add(auth_client, csrf, last_name=name) for name in ("Яковлева", "Абрамова", "Борисова")]
    for participant, value in zip(participants, (9, 9, 8)):
        score(auth_client, csrf, participant, value, value)
    results = auth_client.get("/api/results").get_json()["results"]
    assert [item["last_name"] for item in results] == ["Абрамова", "Яковлева", "Борисова"]
    assert [item["rank"] for item in results] == [1, 1, 3]
    by_name = auth_client.get("/api/results?sort=name").get_json()["results"]
    assert [item["last_name"] for item in by_name] == ["Абрамова", "Борисова", "Яковлева"]
    assert [item["rank"] for item in by_name] == [1, 3, 1]


def test_notifications_respect_user_preference(auth_client, csrf, app, user):
    participant = add(auth_client, csrf)
    with app.app_context():
        connection = get_db()
        assert connection.execute("SELECT count(*) FROM notifications").fetchone()[0] == 1
        connection.execute("UPDATE users SET notifications=0 WHERE id=?", (user["id"],))
        connection.commit()
    score(auth_client, csrf, participant)
    add(auth_client, csrf, first_name="Вера")
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM notifications").fetchone()[0] == 1


def test_other_judge_cannot_read_modify_score_or_delete(app, auth_client, csrf):
    participant = add(auth_client, csrf)
    score(auth_client, csrf, participant)
    other = app.test_client()
    response = other.post("/auth/register", json={"email": "other@example.org", "password": "StrongPass123"}, headers=csrf(other))
    assert response.status_code == 201
    other.post("/auth/login", json={"email": "other@example.org", "password": "StrongPass123"}, headers=csrf(other))
    assert other.get("/api/participants").get_json()["participants"] == []
    assert other.get("/api/results").get_json()["results"] == []
    assert other.patch(f"/api/participants/{participant['id']}", json={"comment": "hack"}, headers=csrf(other)).status_code == 404
    assert other.delete(f"/api/participants/{participant['id']}", headers=csrf(other)).status_code == 404
    assert other.put(f"/api/participants/{participant['id']}/score", json={"technique": 0, "artistry": 0}, headers=csrf(other)).status_code == 404
