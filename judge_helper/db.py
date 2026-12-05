"""SQLite persistence; every request owns and closes its connection."""

from pathlib import Path
import sqlite3

from flask import current_app, g


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    notifications INTEGER NOT NULL DEFAULT 1 CHECK(notifications IN (0, 1))
);
CREATE TABLE IF NOT EXISTS login_attempts (
    email TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL DEFAULT 0,
    locked_until REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS participants (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    first_name TEXT NOT NULL CHECK(length(first_name) BETWEEN 1 AND 80),
    last_name TEXT NOT NULL CHECK(length(last_name) BETWEEN 1 AND 80),
    category TEXT NOT NULL CHECK(category IN ('Дети', 'Юниоры', 'Взрослые', 'Ветераны')),
    comment TEXT NOT NULL DEFAULT '' CHECK(length(comment) <= 1000),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE(id, user_id)
);
CREATE INDEX IF NOT EXISTS participants_owner ON participants(user_id, category);
CREATE TABLE IF NOT EXISTS scores (
    participant_id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    technique INTEGER NOT NULL CHECK(technique BETWEEN 0 AND 1000),
    artistry INTEGER NOT NULL CHECK(artistry BETWEEN 0 AND 1000),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY(participant_id, user_id) REFERENCES participants(id, user_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    is_read INTEGER NOT NULL DEFAULT 0 CHECK(is_read IN (0, 1))
);
CREATE INDEX IF NOT EXISTS notifications_owner ON notifications(user_id, id);
"""


def get_db():
    if "db" not in g:
        database = current_app.config["DATABASE"]
        if database != ":memory:":
            Path(database).parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(database, timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_db)
    with app.app_context():
        get_db().executescript(SCHEMA)
        get_db().commit()
