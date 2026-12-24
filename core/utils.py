"""Small, dependency-light helpers shared across the core package."""
from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any, Iterable

import numpy as np
import pandas as pd

_WS = re.compile(r"\s+")


# --------------------------------------------------------------------------- #
# dtype helpers (written to work on pandas 1.5 → 3.x)
# --------------------------------------------------------------------------- #
def is_numeric(series: pd.Series) -> bool:
    """True for int/float dtypes (booleans are *not* numeric here)."""
    return bool(pd.api.types.is_numeric_dtype(series.dtype)
                and not pd.api.types.is_bool_dtype(series.dtype))


def is_datetime(series: pd.Series) -> bool:
    return bool(pd.api.types.is_datetime64_any_dtype(series.dtype))


def is_text(series: pd.Series) -> bool:
    """True for object / string dtypes (not categorical)."""
    return bool(pd.api.types.is_object_dtype(series.dtype)
                or pd.api.types.is_string_dtype(series.dtype)) and not isinstance(
        series.dtype, pd.CategoricalDtype)


def as_clean_text(series: pd.Series) -> pd.Series:
    """Return a ``string`` series with trimmed, single-spaced values."""
    text = series.astype("string")
    return text.str.strip().str.replace(_WS, " ", regex=True)


def numeric_like(series: pd.Series) -> pd.Series:
    """Coerce text to numbers (thousand separators allowed); failures → NaN."""
    if is_numeric(series):
        return series.astype(float)
    text = as_clean_text(series)
    text = text.str.replace(r"^(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?)$",
                            lambda m: m.group(1).replace(",", ""), regex=True)
    return pd.to_numeric(text, errors="coerce").astype(float)


def human_bytes(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} GB"


# --------------------------------------------------------------------------- #
# serialisation
# --------------------------------------------------------------------------- #
def to_jsonable(obj: Any) -> Any:
    """Recursively convert numpy / pandas objects to plain JSON types."""
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        value = float(obj)
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return obj.isoformat()
    if obj is pd.NA or obj is pd.NaT:
        return None
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, np.ndarray, pd.Index)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, pd.Series):
        return to_jsonable(obj.to_dict())
    if isinstance(obj, pd.DataFrame):
        return to_jsonable(obj.to_dict(orient="records"))
    return str(obj)


def unique_preserve(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def format_number(value: Any, digits: int = 2) -> str:
    """Compact, human friendly number formatting for tables and reports."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}"
    if isinstance(value, (float, np.floating)):
        value = float(value)
        if value != 0 and (abs(value) >= 1e9 or abs(value) < 10 ** -digits):
            return f"{value:.3g}"
        return f"{value:,.{digits}f}"
    return str(value)


# --------------------------------------------------------------------------- #
# statistics / parsing helpers
# --------------------------------------------------------------------------- #
def iqr_bounds(series: pd.Series, k: float = 1.5) -> tuple[float, float, float, float, float]:
    """Return ``(q1, q3, iqr, lower, upper)`` using the Tukey fences."""
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return (math.nan,) * 5
    q1, q3 = float(clean.quantile(0.25)), float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, iqr, q1 - k * iqr, q3 + k * iqr


def to_datetime_safe(series: pd.Series) -> pd.Series:
    """Parse mixed date strings quietly; unparseable values become NaT."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(series, errors="coerce", format="mixed")
        except (TypeError, ValueError):  # pandas < 2.0 has no format="mixed"
            return pd.to_datetime(series, errors="coerce")


def restore_text_dtype(new: pd.Series, old_dtype) -> pd.Series:
    """Give a cleaned text series back its original storage type."""
    if pd.api.types.is_object_dtype(old_dtype):
        return new.astype(object).where(new.notna(), np.nan)
    try:
        return new.astype(old_dtype)
    except (TypeError, ValueError):
        return new
