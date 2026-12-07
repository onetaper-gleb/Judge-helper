"""WSGI entry point for HTTPS hosting; use run.py for local HTTP development."""

from judge_helper import create_app


application = create_app({"SESSION_COOKIE_SECURE": True})
