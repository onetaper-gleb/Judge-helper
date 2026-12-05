"""Email/password authentication with bounded inputs and persistent login throttling."""

from functools import wraps
import re
import sqlite3
import time

from flask import Blueprint, current_app, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db


bp = Blueprint("auth", __name__, url_prefix="/auth")
MAX_ATTEMPTS = 5
LOCK_SECONDS = 15 * 60
_EMAIL = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+\Z"
)
# Check a real hash even for an unknown email, avoiding an immediate timing oracle.
_DUMMY_HASH = generate_password_hash("DummyAccountPassword938")


def current_user():
    """Return the signed-in database row, or None for an anonymous/stale session."""
    if "auth_user" not in g:
        user_id = session.get("user_id")
        g.auth_user = (
            get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if isinstance(user_id, int)
            else None
        )
        if g.auth_user is None:
            session.pop("user_id", None)
    return g.auth_user


def user_json(user):
    return {
        "id": user["id"],
        "email": user["email"],
        "notifications": bool(user["notifications"]),
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return jsonify(error="Необходимо войти в аккаунт."), 401
        return view(*args, **kwargs)

    return wrapped


def _credentials():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    email, password = data.get("email"), data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return None
    email = email.strip().casefold()
    if (
        len(email) > 254
        or not _EMAIL.fullmatch(email)
        or len(email.split("@")[0]) > 64
        or email.startswith(".")
        or ".@" in email
        or ".." in email
        or not 1 <= len(password) <= 128
    ):
        return None
    return email, password


def _password_is_strong(password):
    return (
        len(password) >= 10
        and any(char.islower() for char in password)
        and any(char.isupper() for char in password)
        and any(char.isdigit() for char in password)
    )


def _sign_in(user):
    # A fresh session drops the anonymous session token and all previous identity data.
    session.clear()
    session["user_id"] = user["id"]
    g.auth_user = user


@bp.post("/register")
def register():
    credentials = _credentials()
    if credentials is None:
        return jsonify(error="Укажите корректный email и пароль длиной до 128 символов."), 400
    email, password = credentials
    if not _password_is_strong(password):
        return jsonify(error="Пароль: не менее 10 символов, строчная и заглавная буквы, цифра."), 400
    db = get_db()
    password_hash = generate_password_hash(
        password, method=current_app.config.get("PASSWORD_HASH_METHOD", "scrypt")
    )
    try:
        with db:
            cursor = db.execute(
                "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                (email, password_hash),
            )
    except sqlite3.IntegrityError:
        return jsonify(error="Аккаунт с таким email уже существует."), 409
    user = db.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
    _sign_in(user)
    return jsonify(user_json(user)), 201


@bp.post("/login")
def login():
    credentials = _credentials()
    if credentials is None:
        return jsonify(error="Укажите корректный email и пароль длиной до 128 символов."), 400
    email, password = credentials
    db = get_db()
    now = time.time()
    attempt = db.execute("SELECT * FROM login_attempts WHERE email = ?", (email,)).fetchone()
    if attempt and attempt["locked_until"] > now:
        response = jsonify(error="Слишком много попыток. Повторите вход через 15 минут.")
        response.headers["Retry-After"] = str(max(1, int(attempt["locked_until"] - now)))
        return response, 429
    previous = attempt["attempts"] if attempt and not attempt["locked_until"] else 0
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    valid = check_password_hash(user["password_hash"] if user else _DUMMY_HASH, password)
    if not user or not valid:
        count = previous + 1
        locked_until = now + LOCK_SECONDS if count >= MAX_ATTEMPTS else 0
        with db:
            db.execute(
                "INSERT INTO login_attempts (email, attempts, locked_until) VALUES (?, ?, ?) "
                "ON CONFLICT(email) DO UPDATE SET attempts=excluded.attempts, "
                "locked_until=excluded.locked_until",
                (email, count, locked_until),
            )
        return jsonify(error="Неверный email или пароль."), 401
    with db:
        db.execute("DELETE FROM login_attempts WHERE email = ?", (email,))
    _sign_in(user)
    return jsonify(user_json(user))


@bp.post("/logout")
def logout():
    session.clear()
    g.auth_user = None
    return jsonify(message="Вы вышли из аккаунта.")


@bp.get("/me")
@login_required
def me():
    return jsonify(user_json(current_user()))
