"""CSRF protection and security headers (no external dependency)."""
from __future__ import annotations

import hmac
import secrets

from flask import Flask, abort, request, session

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def csrf_token() -> str:
    """Return (and lazily create) the per-session CSRF token."""
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def init_security(app: Flask) -> None:
    @app.before_request
    def _verify_csrf() -> None:
        if request.method in SAFE_METHODS or app.config.get("TESTING_DISABLE_CSRF"):
            return
        sent = request.headers.get("X-CSRFToken") or request.form.get("csrf_token", "")
        expected = session.get("_csrf", "")
        if not expected or not hmac.compare_digest(str(sent), str(expected)):
            abort(400, description="Security token missing or expired – reload the page and try again.")

    @app.after_request
    def _headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.jinja_env.globals["csrf_token"] = csrf_token
