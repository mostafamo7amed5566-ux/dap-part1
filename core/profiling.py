"""Dataset profiling: automatic type detection and the data-quality report.

Nothing in this module refers to specific column names – every decision is
derived from the *values* of the uploaded dataset.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from . import constants as C
from .utils import (as_clean_text, human_bytes, is_datetime, is_numeric,
                    is_text, numeric_like, to_datetime_safe)

SAMPLE_SIZE = 5000
_ID_NAME = re.compile(r"(?i:(?:^|[_\s\-])(?:id|uuid|guid|key)$)|(?:Id|ID|UUID|GUID)$")
_DATE_LIKE = re.compile(
    r"^\s*(?:\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}"
    r"|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4})")


@dataclass
class ColumnProfile:
    """Everything the UI needs to know about one column."""

    name: str
    dtype: str
    semantic: str
    non_null: int
    missing: int
    missing_pct: float
    unique: int
    samples: list = field(default_factory=list)

    @property
    def detection_basis(self) -> str:
        return {
            C.NUMERIC: "Numeric storage type",
            C.NUMERIC_TEXT: "At least 90% of sampled text parses as numbers",
            C.DATETIME: "Date storage type or date-like values",
            C.BOOLEAN: "Boolean storage type or paired true/false values",
            C.IDENTIFIER: "Unique values with an ID-like name or integer sequence",
            C.CATEGORICAL: "Repeated values or categorical storage type",
            C.MULTI_LABEL: "Repeated tokens separated by a delimiter",
            C.CONSTANT: "One distinct non-null value",
            C.EMPTY: "No usable values detected",
            C.TEXT: "Text with many distinct values",
        }.get(self.semantic, "Derived from column values")

    @property
    def label(self) -> str:
        return C.SEMANTIC_LABELS.get(self.semantic, self.semantic)


# --------------------------------------------------------------------------- #
# type detection
# --------------------------------------------------------------------------- #
def detect_multilabel_delimiter(series: pd.Series) -> Optional[str]:
    """Return the delimiter if the column holds several values per cell."""
    if not (is_text(series) or isinstance(series.dtype, pd.CategoricalDtype)):
        return None
    values = series.dropna()
    if values.empty:
        return None
    if len(values) > SAMPLE_SIZE:
        values = values.sample(SAMPLE_SIZE, random_state=0)
    text = as_clean_text(values)
    for delim in C.MULTI_LABEL_DELIMITERS:
        has = text.str.contains(re.escape(delim), regex=True)
        if has.mean() < 0.2:
            continue
        tokens = text[has].str.split(re.escape(delim)).explode().str.strip()
        tokens = tokens[tokens != ""]
        if len(tokens) and tokens.nunique() <= 0.5 * len(tokens) and tokens.str.len().mean() < 60:
            return delim
    return None


def _is_integer_like(values: pd.Series) -> bool:
    nums = pd.to_numeric(values, errors="coerce").dropna()
    return bool(len(nums)) and bool(np.all(np.mod(nums.to_numpy(dtype=float), 1) == 0))


def _looks_like_identifier(name: str, values: pd.Series, nunique: int) -> bool:
    n = len(values)
    if n == 0 or nunique < 20:
        return False
    ratio = nunique / n
    if bool(_ID_NAME.search(str(name))) and ratio >= 0.9:
        return True
    if ratio >= 0.98 and _is_integer_like(values):
        nums = pd.to_numeric(values, errors="coerce").dropna()
        return bool(len(nums)) and (nums.max() - nums.min() + 1) == nunique   # 1..N sequence
    return False


def detect_semantic_type(series: pd.Series) -> str:
    """Classify a column as numeric / categorical / datetime / … from its values."""
    non_null = series.dropna()
    n = len(non_null)
    if n == 0:
        return C.EMPTY
    nunique = int(non_null.nunique())
    if pd.api.types.is_bool_dtype(series.dtype):
        return C.BOOLEAN
    if is_datetime(series):
        return C.DATETIME
    if nunique == 1 and len(series) > 1:
        return C.CONSTANT
    if is_numeric(series):
        return C.IDENTIFIER if _looks_like_identifier(series.name, non_null, nunique) else C.NUMERIC
    if isinstance(series.dtype, pd.CategoricalDtype):
        return C.CATEGORICAL
    return _detect_text_semantic(series, non_null, n, nunique)


def _detect_text_semantic(series: pd.Series, non_null: pd.Series, n: int, nunique: int) -> str:
    sample = non_null.sample(SAMPLE_SIZE, random_state=0) if n > SAMPLE_SIZE else non_null
    text = as_clean_text(sample)
    text = text[~text.str.lower().isin(C.PLACEHOLDER_TOKENS)].dropna()
    if text.empty:
        return C.EMPTY
    if numeric_like(text).notna().mean() >= 0.9:
        return (C.IDENTIFIER if _looks_like_identifier(series.name, text, int(text.nunique()))
                else C.NUMERIC_TEXT)
    lowered = set(text.str.lower().unique())
    if len(lowered) == 2 and lowered <= (C.TRUE_WORDS | C.FALSE_WORDS) \
            and lowered & C.TRUE_WORDS and lowered & C.FALSE_WORDS:
        return C.BOOLEAN
    if text.str.match(_DATE_LIKE).mean() >= 0.8 and to_datetime_safe(text).notna().mean() >= 0.9:
        return C.DATETIME
    if detect_multilabel_delimiter(series):
        return C.MULTI_LABEL
    if _ID_NAME.search(str(series.name)) and nunique / n >= 0.9:
        return C.IDENTIFIER
    ratio = nunique / n
    if nunique <= 50 or (ratio <= 0.5 and text.str.len().mean() < 80):
        return C.CATEGORICAL
    return C.TEXT


def profile_columns(df: pd.DataFrame) -> list[ColumnProfile]:
    """Build a :class:`ColumnProfile` for every column."""
    total = len(df)
    profiles = []
    for col in df.columns:
        s = df[col]
        missing = int(s.isna().sum())
        samples = [str(v)[:40] for v in s.dropna().drop_duplicates().head(3).tolist()]
        profiles.append(ColumnProfile(
            name=str(col), dtype=str(s.dtype), semantic=detect_semantic_type(s),
            non_null=total - missing, missing=missing,
            missing_pct=round(100 * missing / total, 2) if total else 0.0,
            unique=int(s.nunique()), samples=samples))
    return profiles


def semantic_groups(profiles: list[ColumnProfile]) -> dict[str, list[str]]:
    """Group column names by detected semantic type (plus handy UI unions)."""
    groups: dict[str, list[str]] = {k: [] for k in C.SEMANTIC_LABELS}
    for p in profiles:
        groups[p.semantic].append(p.name)
    groups["all"] = [p.name for p in profiles]
    groups["categorical_like"] = groups[C.CATEGORICAL] + groups[C.BOOLEAN]
    groups["numeric_like"] = groups[C.NUMERIC] + groups[C.NUMERIC_TEXT]
    return groups


def overview(df: pd.DataFrame, profiles: list[ColumnProfile]) -> dict:
    groups = semantic_groups(profiles)
    cells = df.shape[0] * df.shape[1]
    missing = int(df.isna().sum().sum())
    return {
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "cells": cells,
        "missing_cells": missing,
        "missing_pct": round(100 * missing / cells, 2) if cells else 0.0,
        "duplicate_rows": int(df.duplicated().sum()),
        "memory": human_bytes(float(df.memory_usage(deep=True).sum())),
        "numeric": len(groups[C.NUMERIC]) + len(groups[C.NUMERIC_TEXT]),
        "categorical": len(groups["categorical_like"]),
        "datetime": len(groups[C.DATETIME]),
        "other": len(profiles) - len(groups[C.NUMERIC]) - len(groups[C.NUMERIC_TEXT])
        - len(groups["categorical_like"]) - len(groups[C.DATETIME]),
    }


# --------------------------------------------------------------------------- #
# descriptive tables used by the Data Explorer
# --------------------------------------------------------------------------- #
def describe_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    if not columns:
        return pd.DataFrame()
    nums = pd.DataFrame({c: numeric_like(df[c]) for c in columns})
    return nums.describe().T.rename_axis("column").reset_index()


def describe_categorical(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    rows = []
    for col in columns:
        s = df[col].dropna()
        vc = s.astype("string").value_counts()
        rows.append({
            "column": col, "count": int(len(s)), "unique": int(s.nunique()),
            "top": vc.index[0] if len(vc) else None,
            "freq": int(vc.iloc[0]) if len(vc) else 0,
        })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# data-quality report
# --------------------------------------------------------------------------- #

# Keep the public profiling API available to existing callers.
from .quality import build_quality_report  # noqa: E402, F401
