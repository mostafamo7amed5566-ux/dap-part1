"""Reading user uploads (CSV / TSV / Excel) into DataFrames.

The loader never assumes anything about the columns: it only handles file
format concerns (encoding, delimiter, sheets, empty rows/columns).
"""
from __future__ import annotations

import csv
import io
import logging
import os
from dataclasses import dataclass, field

import pandas as pd

from .exceptions import UnsupportedFileError

log = logging.getLogger(__name__)

_ENCODINGS = ("utf-8-sig", "utf-8", "cp1256", "cp1252", "latin-1")
_EXCEL_EXT = {".xlsx", ".xlsm", ".xls"}
_CANDIDATE_DELIMS = [",", ";", "\t", "|"]


@dataclass
class LoadedUpload:
    """Result of reading a file: one frame per sheet (CSV → one frame)."""

    filename: str
    kind: str                                   # "csv" | "excel"
    frames: dict[str, pd.DataFrame] = field(default_factory=dict)

    @property
    def is_multi_sheet(self) -> bool:
        return len(self.frames) > 1

    def best_sheet(self) -> str:
        """Name of the sheet that most likely holds the data (largest area)."""
        return max(self.frames, key=lambda n: self.frames[n].shape[0] * self.frames[n].shape[1])


def read_upload(data: bytes, filename: str) -> LoadedUpload:
    """Parse raw bytes according to the file extension."""
    ext = os.path.splitext(filename)[1].lower()
    if not data:
        raise UnsupportedFileError("The uploaded file is empty.")
    if ext in _EXCEL_EXT:
        frames = _read_excel(data, ext)
        return LoadedUpload(filename, "excel", frames)
    if ext in {".csv", ".tsv", ".txt"}:
        return LoadedUpload(filename, "csv", {"data": _read_csv(data, force_tab=(ext == ".tsv"))})
    raise UnsupportedFileError(f"Unsupported file type '{ext or 'unknown'}'. Upload a CSV or Excel file.")


# --------------------------------------------------------------------------- #
# CSV
# --------------------------------------------------------------------------- #
def _detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(_CANDIDATE_DELIMS)).delimiter
    except csv.Error:
        first_lines = sample.splitlines()[:5]
        counts = {d: sum(line.count(d) for line in first_lines) for d in _CANDIDATE_DELIMS}
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else ","


def _read_csv(data: bytes, force_tab: bool = False) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in _ENCODINGS:
        try:
            sample = data[:20000].decode(encoding, errors="strict" if encoding != "latin-1" else "replace")
            delimiter = "\t" if force_tab else _detect_delimiter(sample)
            frame = pd.read_csv(io.BytesIO(data), encoding=encoding, sep=delimiter, low_memory=False)
            return finalize_frame(frame)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except pd.errors.EmptyDataError as exc:
            raise UnsupportedFileError("The CSV file has no data.") from exc
        except pd.errors.ParserError as exc:
            raise UnsupportedFileError(f"The CSV file is malformed: {exc}") from exc
    raise UnsupportedFileError(f"Could not decode the file (tried {', '.join(_ENCODINGS)}): {last_error}")


# --------------------------------------------------------------------------- #
# Excel
# --------------------------------------------------------------------------- #
def _read_excel(data: bytes, ext: str) -> dict[str, pd.DataFrame]:
    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
    except ImportError as exc:  # missing xlrd / openpyxl
        raise UnsupportedFileError(
            "Reading this Excel format needs an extra package "
            "(pip install openpyxl xlrd).") from exc
    except Exception as exc:  # corrupt or password protected workbooks
        raise UnsupportedFileError(f"The Excel file could not be read: {exc}") from exc
    frames: dict[str, pd.DataFrame] = {}
    for name, frame in sheets.items():
        try:
            frames[str(name)] = finalize_frame(frame)
        except UnsupportedFileError:
            log.info("Skipping empty sheet %s", name)
    if not frames:
        raise UnsupportedFileError("The workbook has no sheet with data.")
    return frames


# --------------------------------------------------------------------------- #
# common post-processing
# --------------------------------------------------------------------------- #
def finalize_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalise column names and drop completely empty rows / columns."""
    frame = frame.copy()
    frame.columns = _unique_names([str(c).strip() for c in frame.columns])
    unnamed_empty = [c for c in frame.columns
                     if c.startswith("Unnamed:") and frame[c].isna().all()]
    frame = frame.drop(columns=unnamed_empty)
    frame = frame.dropna(axis=0, how="all").dropna(axis=1, how="all")
    frame = frame.reset_index(drop=True)
    if frame.shape[0] == 0 or frame.shape[1] == 0:
        raise UnsupportedFileError("The file contains no usable rows or columns.")
    return frame


def _unique_names(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    result = []
    for i, name in enumerate(names):
        base = name or f"column_{i + 1}"
        if base in seen:
            seen[base] += 1
            result.append(f"{base}_{seen[base]}")
        else:
            seen[base] = 0
            result.append(base)
    return result
