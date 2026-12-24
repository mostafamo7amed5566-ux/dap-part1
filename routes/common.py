"""Helpers shared by all blueprints."""
from __future__ import annotations

import functools
import math
from typing import Callable, Optional
from urllib.parse import urlparse

import numpy as np
import pandas as pd
from flask import current_app, flash, redirect, request, session, url_for

from config import Config
from core import constants as C
from core.exceptions import InvalidOperationError, NoDatasetError
from core.profiling import ColumnProfile, profile_columns, semantic_groups
from core.state import Workspace, WorkspaceStore
from core.utils import format_number


def store() -> WorkspaceStore:
    return current_app.extensions["dap_store"]


def config() -> Config:
    return current_app.config["DAP"]


def get_workspace(create: bool = False) -> Optional[Workspace]:
    """The workspace of the current browser session."""
    ws = store().get(session.get("sid"))
    if ws is None and create:
        ws = store().create()
        session["sid"] = ws.sid
    return ws


def require_workspace() -> Workspace:
    ws = get_workspace()
    if ws is None or not ws.has_data:
        raise NoDatasetError("Upload a dataset first.")
    return ws


def needs_data(view: Callable) -> Callable:
    """Decorator for pages that make no sense without a dataset."""
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        ws = get_workspace()
        if ws is None or not ws.has_data:
            flash("Upload a dataset to get started.", "info")
            return redirect(url_for("main.upload"))
        return view(*args, **kwargs)
    return wrapper


def requested_source(ws: Workspace) -> str:
    """Which stage of the data the page should use (``?source=`` / form field)."""
    value = request.values.get("source") or (request.get_json(silent=True) or {}).get("source") or "working"
    return value if value in ws.available_sources() else "working"


def profiles_for(ws: Workspace, source: str = "working") -> list[ColumnProfile]:
    """Column profiles, cached until the dataset changes."""
    key = ("profiles", source)
    if key not in ws.cache:
        ws.cache[key] = profile_columns(ws.frame(source))
    return ws.cache[key]


def groups_for(ws: Workspace, source: str = "working") -> dict:
    return semantic_groups(profiles_for(ws, source))


def is_ajax() -> bool:
    return request.headers.get("X-Requested-With") == "fetch" or request.is_json


def json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InvalidOperationError("Expected a JSON request body.")
    return data


def safe_redirect_target(default_endpoint: str) -> str:
    """Return to the page the user came from – but only if it is on this site."""
    referrer = request.referrer
    if referrer and urlparse(referrer).netloc == request.host:
        return referrer
    return url_for(default_endpoint)


def form_float(name: str, default: Optional[float] = None) -> Optional[float]:
    raw = (request.form.get(name) or "").strip()
    if raw == "":
        return default
    try:
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError("Number must be finite")
        return value
    except ValueError as exc:
        raise InvalidOperationError(f"'{raw}' is not a valid number for '{name}'.") from exc


def form_int(name: str, default: int) -> int:
    value = form_float(name, default)
    if value is None or not float(value).is_integer():
        raise InvalidOperationError(f"'{name}' must be a whole number.")
    return int(value)


def cell_text(value, mode: str = "raw") -> str:
    """Format one cell for display (HTML escaping is done by Jinja)."""
    if value is None or value is pd.NA or value is pd.NaT or (isinstance(value, float) and np.isnan(value)):
        return "—"
    if mode == "stats":
        return format_number(value)
    if isinstance(value, (float, np.floating)):
        return f"{float(value):.6g}"
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d %H:%M") if (value.hour or value.minute) else value.strftime("%Y-%m-%d")
    text = str(value)
    return text if len(text) <= 160 else text[:157] + "…"


def table_data(df: pd.DataFrame, max_rows: Optional[int] = None, mode: str = "raw") -> dict:
    """Convert a DataFrame into ``{columns, rows}`` for the table macro."""
    truncated = max_rows is not None and len(df) > max_rows
    frame = df.head(max_rows) if max_rows else df
    return {"columns": [str(c) for c in frame.columns],
            "rows": [[cell_text(v, mode) for v in row] for row in frame.itertuples(index=False, name=None)],
            "truncated": truncated, "total": len(df),
            "numeric": [bool(pd.api.types.is_numeric_dtype(frame[c].dtype)) for c in frame.columns]}


def column_options(profiles: list[ColumnProfile]) -> list[dict]:
    return [{"name": p.name, "semantic": p.semantic, "label": p.label} for p in profiles]


def chart_columns(profiles: list[ColumnProfile]) -> dict[str, list[str]]:
    """Column lists the chart form offers for each field type."""
    groups = semantic_groups(profiles)
    return {
        "numeric": groups[C.NUMERIC] + groups[C.NUMERIC_TEXT],
        "categorical": groups["categorical_like"],
        "any": [p.name for p in profiles if p.semantic not in (C.EMPTY, C.IDENTIFIER)] or groups["all"],
        "all": groups["all"],
    }
