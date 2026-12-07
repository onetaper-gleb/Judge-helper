"""PDF export and in-app notifications: 18 independent acceptance checks."""

from io import BytesIO

from pypdf import PdfReader

from judge_helper.reporting import render_protocol


def add_scored(client, csrf, *, first="Анна", last="Иванова", category="Дети", score=8):
    response = client.post("/api/participants", json={
        "first_name": first, "last_name": last, "category": category, "comment": "",
    }, headers=csrf(client))
    assert response.status_code == 201
    participant = response.get_json()["participant"]
    response = client.put(f'/api/participants/{participant["id"]}/score', json={
        "technique": score, "artistry": score,
    }, headers=csrf(client))
    assert response.status_code == 200
    return participant


def pdf_text(data):
    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() for page in reader.pages)


def test_notifications_require_authentication(client):
    assert client.get("/api/notifications").status_code == 401


def test_settings_require_authentication(client, csrf):
    assert client.patch("/api/notifications/settings", json={"enabled": False},
                        headers=csrf(client)).status_code == 401


def test_read_notifications_requires_authentication(client, csrf):
    assert client.post("/api/notifications/read", json={}, headers=csrf(client)).status_code == 401


def test_pdf_requires_authentication(client):
    assert client.get("/api/protocol.pdf").status_code == 401


def test_empty_protocol_is_rejected(auth_client):
    response = auth_client.get("/api/protocol.pdf")
    assert response.status_code == 400
    assert response.get_json()["error"]


def test_pdf_contains_cyrillic_scores_and_signature_fields(auth_client, csrf):
    add_scored(auth_client, csrf, first="Елена", last="Ёлкина", score=9.25)
    response = auth_client.get("/api/protocol.pdf")
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert "attachment" in response.headers["Content-Disposition"]
    assert response.headers["Cache-Control"] == "no-store"
    text = pdf_text(response.data)
    for expected in ("Помощник судьи", "Ёлкина Елена", "Дети", "9.25",
                     "Судья:", "Главный судья:", "Секретарь:", "Страница 1", "UTC"):
        assert expected in text


def test_pdf_category_filter_excludes_other_categories(auth_client, csrf):
    add_scored(auth_client, csrf, first="Детский", category="Дети")
    add_scored(auth_client, csrf, first="Взрослый", category="Взрослые")
    response = auth_client.get("/api/protocol.pdf", query_string={"category": "Дети"})
    assert response.status_code == 200
    text = pdf_text(response.data)
    assert "Детский" in text
    assert "Взрослый" not in text


def test_pdf_rejects_unknown_category(auth_client, csrf):
    add_scored(auth_client, csrf)
    response = auth_client.get("/api/protocol.pdf", query_string={"category": "Без категории"})
    assert response.status_code == 400


def test_pdf_escapes_markup_in_names_and_judge_email():
    rows = [{"rank": 1, "last_name": "<Иванов>&", "first_name": "Анна",
             "category": "Дети", "technique": 7.25, "artistry": 8.75, "total": 8.0}]
    text = pdf_text(render_protocol(rows, "<judge>&@example.org"))
    assert "<Иванов>& Анна" in text
    assert "<judge>&@example.org" in text
    assert "8.00" in text


def test_large_protocol_paginates_and_keeps_last_participant():
    rows = [{"rank": index + 1, "last_name": f"Участник{index:04d}", "first_name": "Анна",
             "category": "Юниоры", "technique": 8, "artistry": 9, "total": 8.5}
            for index in range(1000)]
    pdf = render_protocol(rows, "judge@example.org")
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) > 10
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "Участник0000" in text
    assert "Участник0999" in text
    assert f"Страница {len(reader.pages)}" in text
    assert all("Место" in page.extract_text() for page in reader.pages[:-1])


def test_long_names_are_wrapped_without_losing_text():
    rows = [{"rank": 1, "last_name": "Оченьдлиннаяфамилия" * 4,
             "first_name": "Оченьдлинноеимя" * 5, "category": "Ветераны",
             "technique": 10, "artistry": 10, "total": 10}]
    text = pdf_text(render_protocol(rows, "judge@example.org"))
    compact = "".join(text.split())
    assert rows[0]["last_name"] in compact
    assert rows[0]["first_name"] in compact
    assert "10.00" in text


def test_notification_feed_starts_empty_and_enabled(auth_client):
    response = auth_client.get("/api/notifications")
    assert response.status_code == 200
    assert response.get_json() == {"enabled": True, "notifications": []}


def test_disabling_notifications_prevents_new_events(auth_client, csrf):
    response = auth_client.patch("/api/notifications/settings", json={"enabled": False},
                                 headers=csrf(auth_client))
    assert response.status_code == 200
    add_scored(auth_client, csrf)
    feed = auth_client.get("/api/notifications").get_json()
    assert feed == {"enabled": False, "notifications": []}


def test_reenabling_notifications_restores_event_creation(auth_client, csrf):
    for enabled in (False, True):
        response = auth_client.patch("/api/notifications/settings", json={"enabled": enabled},
                                     headers=csrf(auth_client))
        assert response.status_code == 200
    add_scored(auth_client, csrf)
    feed = auth_client.get("/api/notifications").get_json()
    assert feed["enabled"] is True
    assert feed["notifications"]
    assert all(item["is_read"] is False for item in feed["notifications"])


def test_notification_preference_requires_a_json_boolean(auth_client, csrf):
    for invalid in ({}, [], {"enabled": 1}, {"enabled": "false"}, {"enabled": None}):
        response = auth_client.patch("/api/notifications/settings", json=invalid,
                                     headers=csrf(auth_client))
        assert response.status_code == 400
    assert auth_client.get("/api/notifications").get_json()["enabled"] is True


def test_read_all_marks_every_own_notification(auth_client, csrf):
    add_scored(auth_client, csrf)
    assert auth_client.get("/api/notifications").get_json()["notifications"]
    response = auth_client.post("/api/notifications/read", json={}, headers=csrf(auth_client))
    assert response.status_code == 200
    assert all(row["is_read"] is True for row in
               auth_client.get("/api/notifications").get_json()["notifications"])


def test_protocol_notifications_and_preferences_are_isolated(app, auth_client, csrf):
    add_scored(auth_client, csrf, first="Секретный")
    other = app.test_client()
    response = other.post("/auth/register", json={
        "email": "other@example.org", "password": "AnotherPass123",
    }, headers=csrf(other))
    assert response.status_code == 201
    assert other.get("/api/protocol.pdf").status_code == 400
    assert other.get("/api/notifications").get_json()["notifications"] == []
    other.patch("/api/notifications/settings", json={"enabled": False}, headers=csrf(other))
    other.post("/api/notifications/read", json={}, headers=csrf(other))
    own = auth_client.get("/api/notifications").get_json()
    assert own["enabled"] is True
    assert any(item["is_read"] is False for item in own["notifications"])


def test_notification_feed_is_newest_first_and_has_event_messages(auth_client, csrf):
    add_scored(auth_client, csrf, first="Первый")
    add_scored(auth_client, csrf, first="Второй")
    rows = auth_client.get("/api/notifications").get_json()["notifications"]
    assert len(rows) >= 2
    assert [item["id"] for item in rows] == sorted((item["id"] for item in rows), reverse=True)
    assert all(item["message"] and item["created_at"] for item in rows)
