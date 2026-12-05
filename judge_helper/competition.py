"""Participants, exact decimal scoring and category-specific standings."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
import unicodedata

from flask import Blueprint, jsonify, request

from .auth import current_user, login_required
from .db import get_db


bp = Blueprint("competition", __name__)
CATEGORIES = ("Дети", "Юниоры", "Взрослые", "Ветераны")
_SELECT = """SELECT p.*, s.technique, s.artistry FROM participants p
LEFT JOIN scores s ON s.participant_id = p.id AND s.user_id = p.user_id
WHERE p.user_id = ?"""


def score_value(raw):
    """Convert a score in [0, 10] to hundredths without binary rounding."""
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float, Decimal)):
        raise ValueError("Балл должен быть числом от 0 до 10 с точностью до сотых.")
    text = str(raw).strip()
    if not re.fullmatch(r"-?\d+(?:\.\d{1,2})?", text, flags=re.ASCII):
        raise ValueError("Балл должен быть числом от 0 до 10 с точностью до сотых.")
    try:
        value = Decimal(text)
        if not value.is_finite() or value < 0 or value > 10:
            raise ValueError("Балл должен быть от 0 до 10 включительно.")
        return int(value * 100)
    except InvalidOperation as exc:
        raise ValueError("Некорректный балл.") from exc


def calculate_total(technique, artistry):
    """Arithmetic mean, rounded to two decimals (half up). Inputs: hundredths."""
    return float((Decimal(technique + artistry) / 200).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _serialize(row):
    item = {key: row[key] for key in ("id", "first_name", "last_name", "category", "comment")}
    scored = row["technique"] is not None
    item.update(
        technique=row["technique"] / 100 if scored else None,
        artistry=row["artistry"] / 100 if scored else None,
        total=calculate_total(row["technique"], row["artistry"]) if scored else None,
        rank=None,
    )
    return item


def _find(participant_id, owner):
    # SQLite INTEGER bindings are signed 64-bit; oversized URL IDs are missing,
    # rather than an unhandled OverflowError at the persistence boundary.
    if not 1 <= participant_id <= 2**63 - 1:
        return None
    return get_db().execute(_SELECT + " AND p.id = ?", (owner, participant_id)).fetchone()


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Ожидается JSON-объект.")
    return data


def _participant_data(data, existing=None):
    allowed = {"first_name", "last_name", "category", "comment"}
    if set(data) - allowed:
        raise ValueError("Переданы неизвестные поля участника.")
    result = dict(existing) if existing else {}
    result.update(data)
    for field, title in (("first_name", "Имя"), ("last_name", "Фамилия")):
        value = result.get(field)
        if (
            not isinstance(value, str)
            or not 1 <= len(value.strip()) <= 80
            or any(unicodedata.category(char) == "Cc" for char in value)
        ):
            raise ValueError(f"{title}: требуется от 1 до 80 символов.")
        result[field] = value.strip()
    if result.get("category") not in CATEGORIES:
        raise ValueError("Выберите категорию: Дети, Юниоры, Взрослые или Ветераны.")
    comment = result.get("comment", "")
    if (
        not isinstance(comment, str)
        or len(comment) > 1000
        or any(unicodedata.category(char) == "Cc" for char in comment)
    ):
        raise ValueError("Комментарий должен содержать не более 1000 символов.")
    result["comment"] = comment.strip()
    return result


def _notify(owner, message):
    get_db().execute(
        "INSERT INTO notifications (user_id, message) SELECT id, ? FROM users WHERE id = ? AND notifications = 1",
        (message, owner),
    )


@bp.get("/api/participants")
@login_required
def participants():
    rows = get_db().execute(_SELECT + " ORDER BY p.id", (current_user()["id"],)).fetchall()
    return jsonify(participants=[_serialize(row) for row in rows])


@bp.post("/api/participants")
@login_required
def add_participant():
    try:
        data = _participant_data(_body())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    owner = current_user()["id"]
    connection = get_db()
    with connection:
        cursor = connection.execute(
            "INSERT INTO participants (user_id,first_name,last_name,category,comment) VALUES (?,?,?,?,?)",
            (owner, data["first_name"], data["last_name"], data["category"], data["comment"]),
        )
        _notify(owner, f"Добавлен участник: {data['first_name']} {data['last_name']}.")
    return jsonify(participant=_serialize(_find(cursor.lastrowid, owner))), 201


@bp.patch("/api/participants/<int:participant_id>")
@login_required
def update_participant(participant_id):
    owner = current_user()["id"]
    row = _find(participant_id, owner)
    if row is None:
        return jsonify(error="Участник не найден."), 404
    try:
        existing = {key: row[key] for key in ("first_name", "last_name", "category", "comment")}
        data = _participant_data(_body(), existing)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    with get_db():
        get_db().execute(
            "UPDATE participants SET first_name=?,last_name=?,category=?,comment=? WHERE id=? AND user_id=?",
            (data["first_name"], data["last_name"], data["category"], data["comment"], participant_id, owner),
        )
    return jsonify(participant=_serialize(_find(participant_id, owner)))


@bp.delete("/api/participants/<int:participant_id>")
@login_required
def delete_participant(participant_id):
    owner = current_user()["id"]
    if _find(participant_id, owner) is None:
        return jsonify(error="Участник не найден."), 404
    with get_db():
        get_db().execute("DELETE FROM participants WHERE id=? AND user_id=?", (participant_id, owner))
    return "", 204


@bp.put("/api/participants/<int:participant_id>/score")
@login_required
def score_participant(participant_id):
    owner = current_user()["id"]
    row = _find(participant_id, owner)
    if row is None:
        return jsonify(error="Участник не найден."), 404
    try:
        data = _body()
        if set(data) != {"technique", "artistry"}:
            raise ValueError("Укажите технику и артистизм.")
        technique = score_value(data["technique"])
        artistry = score_value(data["artistry"])
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    with get_db():
        get_db().execute(
            """INSERT INTO scores (participant_id,user_id,technique,artistry) VALUES (?,?,?,?)
            ON CONFLICT(participant_id) DO UPDATE SET technique=excluded.technique,
            artistry=excluded.artistry,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')""",
            (participant_id, owner, technique, artistry),
        )
        _notify(owner, f"Сохранена оценка: {row['first_name']} {row['last_name']}.")
    return jsonify(participant=_serialize(_find(participant_id, owner)))


def get_results(owner, category=None, sort="score"):
    """Shared read model for the HTTP endpoint and protocol export."""
    if category and category not in CATEGORIES:
        raise ValueError("Неизвестная категория.")
    if sort not in ("score", "name"):
        raise ValueError("Неизвестный порядок сортировки.")
    rows = get_db().execute(_SELECT + " AND s.technique IS NOT NULL", (owner,)).fetchall()
    items = [_serialize(row) for row in rows if not category or row["category"] == category]
    def tie_order(item):
        return item["last_name"].casefold(), item["first_name"].casefold(), item["id"]

    items.sort(key=lambda item: (-item["total"], *tie_order(item)))
    categories = {}
    for item in items:
        previous = categories.setdefault(item["category"], {"count": 0, "score": None, "rank": 0})
        previous["count"] += 1
        if previous["score"] != item["total"]:
            previous["rank"] = previous["count"]
            previous["score"] = item["total"]
        item["rank"] = previous["rank"]
    if sort == "name":
        items.sort(key=tie_order)
    return items


list_results = get_results


@bp.get("/api/results")
@login_required
def results():
    try:
        items = get_results(current_user()["id"], request.args.get("category"), request.args.get("sort", "score"))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(results=items)
