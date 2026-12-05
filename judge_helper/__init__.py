"""Application factory for the Judge Helper classroom project."""

import hmac
import os
import secrets
from pathlib import Path

from flask import Flask, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    # Persist a random local key across restarts; never commit secrets to Git.
    key_path = Path(app.instance_path) / "secret.key"
    if not os.environ.get("SECRET_KEY") and not (config or {}).get("SECRET_KEY"):
        try:
            with key_path.open("x", encoding="ascii") as stream:
                stream.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        key = key_path.read_text(encoding="ascii").strip()
    else:
        key = os.environ.get("SECRET_KEY")
    app.config.from_mapping(
        SECRET_KEY=key,
        DATABASE=str(Path(app.instance_path) / "judge-helper.sqlite"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        MAX_CONTENT_LENGTH=32 * 1024,
    )
    if config:
        app.config.update(config)

    from . import auth, competition, db, reporting

    db.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(competition.bp)
    app.register_blueprint(reporting.bp)

    @app.before_request
    def csrf_protection():
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            expected = session.get("csrf_token", "")
            supplied = request.headers.get("X-CSRF-Token", "")
            if not expected or not supplied.isascii() or not hmac.compare_digest(expected, supplied):
                return jsonify(error="Недействительный CSRF-токен. Обновите страницу."), 403
            if not request.is_json and request.method != "DELETE":
                return jsonify(error="Ожидается JSON."), 415
            if request.is_json:
                try:
                    data = request.get_json(silent=True)
                except RecursionError:
                    return jsonify(error="Слишком глубокая вложенность JSON."), 400
                if not isinstance(data, dict):
                    return jsonify(error="Ожидается JSON-объект."), 400
                # JSON permits escaped lone surrogates, but SQLite/UTF-8 cannot store them.
                pending = [data]
                try:
                    while pending:
                        value = pending.pop()
                        if isinstance(value, str):
                            value.encode("utf-8")
                        elif isinstance(value, dict):
                            pending.extend(value.keys())
                            pending.extend(value.values())
                        elif isinstance(value, list):
                            pending.extend(value)
                except UnicodeEncodeError:
                    return jsonify(error="Строки должны содержать корректные символы Unicode."), 400

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/session")
    def api_session():
        session.setdefault("csrf_token", secrets.token_urlsafe(32))
        user = auth.current_user()
        return jsonify(
            csrf_token=session["csrf_token"],
            user={"id": user["id"], "email": user["email"],
                  "notifications": bool(user["notifications"])} if user else None,
        )

    @app.get("/health")
    def health():
        db.get_db().execute("SELECT 1").fetchone()
        return jsonify(status="ok")

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        )
        if request.path.startswith(("/api/", "/auth/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    return app
