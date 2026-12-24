"""Upload, sheet selection and the dashboard."""
from __future__ import annotations

import json
import os
from pathlib import Path

from flask import (Blueprint, current_app, flash, redirect, render_template, request,
                   session, url_for)

from core import eda, profiling
from core.exceptions import InvalidOperationError, UnsupportedFileError
from core.loader import read_upload
from core.visualization import missing_bar_figure, types_donut_figure
from .common import (config, get_workspace, needs_data, profiles_for, store, table_data)

bp = Blueprint("main", __name__)


def _sample_dir() -> Path:
    return Path(current_app.root_path) / "sample_data"


def _samples() -> list[str]:
    folder = _sample_dir()
    if not folder.is_dir():
        return []
    return sorted(p.name for p in folder.iterdir() if p.suffix.lower() in config().ALLOWED_EXTENSIONS)


@bp.route("/")
def home():
    ws = get_workspace()
    if ws is not None and ws.has_data:
        return redirect(url_for("main.dashboard"))
    return redirect(url_for("main.upload"))


@bp.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "GET":
        return render_template("upload.html", samples=_samples(), limit=config().MAX_UPLOAD_MB)
    file = request.files.get("file")
    if file is None or not file.filename:
        raise InvalidOperationError("Choose a CSV or Excel file first.")
    filename = os.path.basename(file.filename)
    if not filename.lower().endswith(config().ALLOWED_EXTENSIONS):
        raise UnsupportedFileError("Unsupported file type. Upload .csv, .tsv, .xlsx or .xls.")
    return _ingest(file.read(), filename)


@bp.route("/sample/<name>", methods=["POST"])
def sample(name: str):
    if name not in _samples():                       # whitelist – never build paths from input
        raise InvalidOperationError("Unknown sample dataset.")
    return _ingest((_sample_dir() / name).read_bytes(), name)


def _ingest(data: bytes, filename: str):
    upload_result = read_upload(data, filename)
    ws = get_workspace(create=True)
    if upload_result.is_multi_sheet:
        ws.pending = upload_result
        return redirect(url_for("main.sheets"))
    sheet, frame = next(iter(upload_result.frames.items()))
    ws.load(frame, filename, "" if upload_result.kind == "csv" else sheet)
    flash(f"Loaded {filename}: {frame.shape[0]:,} rows × {frame.shape[1]} columns.", "success")
    return redirect(url_for("main.dashboard"))


@bp.route("/sheets", methods=["GET", "POST"])
def sheets():
    ws = get_workspace()
    if ws is None or ws.pending is None:
        return redirect(url_for("main.upload"))
    pending = ws.pending
    if request.method == "POST":
        name = request.form.get("sheet", "")
        if name not in pending.frames:
            raise InvalidOperationError("Choose one of the listed sheets.")
        ws.load(pending.frames[name], pending.filename, name)
        flash(f"Loaded sheet '{name}': {ws.working.shape[0]:,} rows × {ws.working.shape[1]} columns.", "success")
        return redirect(url_for("main.dashboard"))
    previews = {n: table_data(f, 5) for n, f in pending.frames.items()}
    info = {n: f.shape for n, f in pending.frames.items()}
    return render_template("sheets.html", pending=pending, previews=previews, info=info,
                           suggested=pending.best_sheet())


@bp.route("/reset", methods=["POST"])
def reset():
    store().delete(session.pop("sid", ""))
    flash("Workspace cleared. You can upload a new dataset.", "info")
    return redirect(url_for("main.upload"))


@bp.route("/dashboard")
@needs_data
def dashboard():
    ws = get_workspace()
    df, profiles = ws.working, profiles_for(ws)
    quality = ws.cache.setdefault(("quality", "working"), profiling.build_quality_report(df, profiles))
    figures = {}
    missing = missing_bar_figure(df)
    if missing is not None:
        figures["missing"] = json.loads(missing.to_json())
    figures["types"] = json.loads(types_donut_figure(profiles).to_json())
    return render_template(
        "dashboard.html", overview=profiling.overview(df, profiles), quality=quality,
        insights=eda.build_insights(df, profiles), figures=figures,
        original_shape=ws.original.shape, preview=table_data(df, 8))
