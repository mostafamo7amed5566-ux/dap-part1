"""Data quality checks and scoring, independent of the web application."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Optional

import pandas as pd

from . import constants as C
from .utils import as_clean_text, iqr_bounds, is_text, numeric_like

if TYPE_CHECKING:
    from .profiling import ColumnProfile

_WS = re.compile(r"\s+")


def find_text_variants(series: pd.Series) -> dict[str, list[str]]:
    """Spellings of the *same* value that differ only by case / whitespace.

    Each list is ordered by frequency, so ``spellings[0]`` is the canonical one.
    """
    counts = series.dropna().astype("string").value_counts()
    groups: dict[str, list[str]] = {}
    for raw in counts.index:
        key = _WS.sub(" ", str(raw).strip()).casefold()
        groups.setdefault(key, []).append(str(raw))
    return {k: v for k, v in groups.items() if len(v) > 1}


def _issue(severity: str, column: Optional[str], kind: str, title: str, detail: str,
           action: str, count: int = 0) -> dict:
    return {"severity": severity, "column": column, "kind": kind, "title": title,
            "detail": detail, "action": action, "count": int(count)}


def build_quality_report(df: pd.DataFrame, profiles: Optional[list[ColumnProfile]] = None) -> dict:
    """Detect common data problems and summarise them as a 0-100 score."""
    if profiles is None:
        from .profiling import profile_columns

        profiles = profile_columns(df)
    n_rows, n_cols = df.shape
    if not n_rows or not n_cols:
        return {
            "score": 0, "grade": "No data",
            "dimensions": dict.fromkeys(("Completeness", "Uniqueness", "Validity", "Consistency"), 0),
            "issues": [_issue("high", None, "empty", "Empty dataset",
                              "There are no rows or columns to assess.", "Upload a dataset with data.")],
            "counts": {"high": 1, "medium": 0, "low": 0},
        }
    issues: list[dict] = []
    total_cells = max(n_rows * n_cols, 1)
    placeholder_cells = whitespace_cells = variant_cells = text_cells = invalid_cells = 0

    for p in profiles:
        s = df[p.name]
        if p.missing:
            sev = "high" if p.missing_pct >= 50 else "medium" if p.missing_pct >= 5 else "low"
            issues.append(_issue(sev, p.name, "missing", "Missing values",
                                 f"{p.missing:,} cells ({p.missing_pct:.1f}%) are empty.",
                                 "Fill, drop rows, or drop the column in Data Cleaning.", p.missing))
        if p.semantic == C.CONSTANT:
            issues.append(_issue("low", p.name, "constant", "Constant column",
                                 "Every value is identical, so it carries no information.",
                                 "Consider dropping the column.", p.non_null))
        if p.semantic == C.IDENTIFIER:
            issues.append(_issue("low", p.name, "identifier", "Identifier column",
                                 "Values are (almost) all unique; they are ignored in statistics.",
                                 "Exclude it from encoding / scaling.", 0))

        if is_text(s):
            text_cells += p.non_null
            clean = as_clean_text(s.dropna())
            raw = s.dropna().astype("string")
            ws_count = int((raw != clean).sum())
            ph_count = int(clean.str.lower().isin(C.PLACEHOLDER_TOKENS).sum())
            if ph_count:
                placeholder_cells += ph_count
                issues.append(_issue("medium", p.name, "placeholder", "Placeholder values",
                                     f"{ph_count:,} cells contain text such as 'unknown' or 'n/a'.",
                                     "Convert them to real missing values.", ph_count))
            if ws_count:
                whitespace_cells += ws_count
                issues.append(_issue("low", p.name, "whitespace", "Stray whitespace",
                                     f"{ws_count:,} cells have leading, trailing or repeated spaces.",
                                     "Standardise text.", ws_count))
            if p.semantic in (C.CATEGORICAL, C.BOOLEAN) and p.unique <= 5000:
                variants = find_text_variants(s)
                if variants:
                    # the most frequent spelling is kept; the rest would be rewritten
                    cells = int(sum(raw.isin(v[1:]).sum() for v in variants.values()))
                    variant_cells += cells
                    example = next(iter(variants.values()))[:3]
                    issues.append(_issue("medium", p.name, "variants", "Inconsistent spelling",
                                         f"{len(variants)} value(s) are written in several ways, e.g. {example}.",
                                         "Standardise text with 'unify' case.", cells))
                nums = numeric_like(clean[~clean.str.lower().isin(C.PLACEHOLDER_TOKENS)])
                numeric_count = int(nums.notna().sum())
                if 0 < numeric_count and numeric_count / max(len(clean), 1) < 0.1:
                    invalid_cells += numeric_count
                    issues.append(_issue("medium", p.name, "mixed_type", "Mixed value types",
                                         f"{numeric_count:,} numeric-looking value(s) appear inside a text column.",
                                         "Review them and use 'Replace values'.", numeric_count))
            if p.semantic == C.NUMERIC_TEXT:
                bad = int((numeric_like(clean[~clean.str.lower().isin(C.PLACEHOLDER_TOKENS)]).isna()).sum())
                invalid_cells += bad
                issues.append(_issue("high", p.name, "numeric_text", "Numbers stored as text",
                                     "The column is numeric but stored as text, so it is excluded from "
                                     "numeric statistics and charts.",
                                     "Convert the data type to numeric.", p.non_null))
            if p.semantic == C.DATETIME:
                issues.append(_issue("medium", p.name, "datetime_text", "Dates stored as text",
                                     "Values look like dates but are stored as text.",
                                     "Convert the data type to datetime.", p.non_null))

        if p.semantic == C.NUMERIC:
            q1, q3, iqr, lo, hi = iqr_bounds(s)
            if iqr == iqr and iqr > 0:
                nums = pd.to_numeric(s, errors="coerce")
                out = int(((nums < lo) | (nums > hi)).sum())
                if out:
                    pct = 100 * out / max(p.non_null, 1)
                    issues.append(_issue("medium" if pct >= 5 else "low", p.name, "outliers",
                                         "Outliers (IQR)",
                                         f"{out:,} values ({pct:.1f}%) fall outside [{lo:,.4g}, {hi:,.4g}].",
                                         "Cap, remove or blank them in Data Cleaning.", out))

    dup = int(df.duplicated().sum())
    if dup:
        issues.append(_issue("medium" if dup / max(n_rows, 1) >= 0.01 else "low", None, "duplicates",
                             "Duplicate rows", f"{dup:,} rows are exact copies of another row.",
                             "Remove duplicates in Data Cleaning.", dup))

    completeness = 1 - int(df.isna().sum().sum()) / total_cells
    uniqueness = 1 - dup / max(n_rows, 1)
    validity = max(0.0, 1 - (placeholder_cells + invalid_cells) / total_cells)
    consistency = max(0.0, 1 - (whitespace_cells + variant_cells) / max(text_cells, 1))
    score = round(100 * (0.35 * completeness + 0.2 * uniqueness + 0.25 * validity + 0.2 * consistency))
    order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: (order[i["severity"]], -i["count"]))
    return {
        "score": int(score),
        "grade": "Excellent" if score >= 90 else "Good" if score >= 75 else "Fair" if score >= 55 else "Poor",
        "dimensions": {"Completeness": round(100 * completeness), "Uniqueness": round(100 * uniqueness),
                       "Validity": round(100 * validity), "Consistency": round(100 * consistency)},
        "issues": issues,
        "counts": {s: sum(1 for i in issues if i["severity"] == s) for s in order},
    }
