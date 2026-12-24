"""Application entry point.

Run with ``python app.py`` (development) or
``flask --app app run`` / ``waitress-serve --call app:create_app`` (production).
"""
from __future__ import annotations

import logging
from typing import Optional

from flask import Flask, flash, jsonify, redirect, render_template, request

from config import Config
from core.exceptions import DataPlatformError
from core.state import WorkspaceStore
from routes import register_blueprints
from routes.common import get_workspace, is_ajax, safe_redirect_target
from routes.security import init_security

log = logging.getLogger("dap")

NAV = [
    ("main.dashboard", "Dashboard", "Overview and data quality"),
    ("explorer.index", "Data Explorer", "Columns, types and rows"),
    ("cleaning.index", "Data Cleaning", "Fix problems step by step"),
    ("eda.index", "Exploratory Analysis", "Statistics and relationships"),
    ("visualization.index", "Visualization", "Interactive charts"),
    ("preprocessing.index", "Data Preprocessing", "Encode, scale, split"),
    ("export.index", "Export & Download", "Data, report, charts"),
]


def create_app(config: Optional[Config] = None) -> Flask:
    """Application factory (makes the app easy to test)."""
    cfg = config or Config.from_env()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=cfg.SECRET_KEY,
        MAX_CONTENT_LENGTH=cfg.MAX_CONTENT_LENGTH,
        SESSION_COOKIE_HTTPONLY=cfg.SESSION_COOKIE_HTTPONLY,
        SESSION_COOKIE_SAMESITE=cfg.SESSION_COOKIE_SAMESITE,
        DAP=cfg,
    )
    app.extensions["dap_store"] = WorkspaceStore(cfg.MAX_WORKSPACES, cfg.WORKSPACE_TTL_SECONDS)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    init_security(app)
    register_blueprints(app)
    _register_context(app)
    _register_error_handlers(app)
    return app


def _register_context(app: Flask) -> None:
    @app.context_processor
    def inject_globals():
        ws = get_workspace()
        return {"ws": ws if ws is not None and ws.has_data else None, "nav": NAV}


def _register_error_handlers(app: Flask) -> None:
    def respond(message: str, status: int, fallback_endpoint: str = "main.upload"):
        if is_ajax():
            return jsonify({"ok": False, "error": message}), status
        flash(message, "error")
        return redirect(safe_redirect_target(fallback_endpoint))

    @app.errorhandler(DataPlatformError)
    def handle_domain_error(error: DataPlatformError):
        return respond(str(error), error.status_code)

    @app.errorhandler(413)
    def handle_too_large(_):
        limit = app.config["DAP"].MAX_UPLOAD_MB
        return respond(f"The file is larger than the {limit} MB limit.", 413)

    @app.errorhandler(400)
    def handle_bad_request(error):
        return respond(getattr(error, "description", "Bad request."), 400)

    @app.errorhandler(404)
    def handle_not_found(_):
        if is_ajax():
            return jsonify({"ok": False, "error": "Not found."}), 404
        return render_template("error.html", code=404, message="That page does not exist."), 404

    @app.errorhandler(Exception)
    def handle_unexpected(error: Exception):
        if hasattr(error, "code") and isinstance(getattr(error, "code"), int) and error.code < 500:
            return error                    # let Flask render other HTTP errors
        log.exception("Unhandled error on %s", request.path)
        message = "Something went wrong while processing your request. The error was logged."
        if is_ajax():
            return jsonify({"ok": False, "error": message}), 500
        return render_template("error.html", code=500, message=message), 500


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
