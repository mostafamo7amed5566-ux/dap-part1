"""In-memory, per-user workspaces.

A *workspace* holds the dataset of one browser session together with the
history of what the user did to it.  Three views of the data exist:

* ``original``  – exactly what was uploaded
* ``working``   – the dataset after the cleaning operations applied so far
* ``processed`` – the output of the preprocessing page (encoded / scaled)
"""
from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from .exceptions import InvalidOperationError
from .loader import LoadedUpload

SOURCES = ("working", "original", "processed")


@dataclass
class Workspace:
    sid: str
    filename: str = ""
    sheet: str = ""
    original: Optional[pd.DataFrame] = None
    working: Optional[pd.DataFrame] = None
    processed: Optional[pd.DataFrame] = None
    train: Optional[pd.DataFrame] = None
    test: Optional[pd.DataFrame] = None
    operations: list = field(default_factory=list)
    preprocessing: Optional[dict] = None
    charts: "OrderedDict[str, dict]" = field(default_factory=OrderedDict)
    pending: Optional[LoadedUpload] = None
    version: int = 0
    created: float = field(default_factory=time.time)
    touched: float = field(default_factory=time.time)
    _undo: list = field(default_factory=list)
    cache: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ #
    @property
    def has_data(self) -> bool:
        return self.working is not None

    def touch(self) -> None:
        self.touched = time.time()

    def _bump(self) -> None:
        self.version += 1
        self.cache.clear()

    # ------------------------------------------------------------------ #
    def load(self, frame: pd.DataFrame, filename: str, sheet: str = "") -> None:
        """Start a fresh analysis with a newly uploaded dataset."""
        self.filename, self.sheet = filename, sheet
        self.original = frame
        self.working = frame.copy()
        self.processed = self.train = self.test = None
        self.operations, self.preprocessing = [], None
        self.charts = OrderedDict()
        self._undo = []
        self.pending = None
        self._bump()

    def frame(self, source: str = "working") -> pd.DataFrame:
        """Return the dataframe of the requested stage."""
        if source not in SOURCES:
            raise InvalidOperationError(f"Unknown data source '{source}'.")
        frame = getattr(self, source)
        if frame is None:
            raise InvalidOperationError(
                "No preprocessed dataset yet – run the Data Preprocessing page first."
                if source == "processed" else "No dataset loaded.")
        return frame

    def available_sources(self) -> list[str]:
        return [s for s in SOURCES if getattr(self, s) is not None]

    # ------------------------------------------------------------------ #
    def commit_cleaning(self, new_frame: pd.DataFrame, record: dict, undo_depth: int) -> None:
        """Replace the working dataset and remember how to go back."""
        self._undo.append((self.working, list(self.operations), self.processed))
        del self._undo[:-undo_depth]
        self.working = new_frame
        self.operations.append(record)
        self.processed = self.train = self.test = None   # now out of date
        self.preprocessing = None
        self._bump()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def undo(self) -> dict:
        if not self._undo:
            raise InvalidOperationError("Nothing to undo.")
        self.working, self.operations, self.processed = self._undo.pop()
        undone = {"message": "Last cleaning step undone."}
        self.train = self.test = None
        self._bump()
        return undone

    def reset_cleaning(self) -> None:
        self.working = self.original.copy()
        self.operations, self._undo = [], []
        self.processed = self.train = self.test = None
        self.preprocessing = None
        self._bump()

    def set_processed(self, processed, train, test, summary: dict) -> None:
        self.processed, self.train, self.test = processed, train, test
        self.preprocessing = summary
        self._bump()


class WorkspaceStore:
    """Thread-safe container with size- and time-based eviction."""

    def __init__(self, max_items: int = 12, ttl_seconds: int = 6 * 3600):
        self._items: "OrderedDict[str, Workspace]" = OrderedDict()
        self._lock = threading.RLock()
        self.max_items = max_items
        self.ttl = ttl_seconds

    def create(self) -> Workspace:
        with self._lock:
            self._purge()
            ws = Workspace(sid=secrets.token_urlsafe(16))
            self._items[ws.sid] = ws
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)
            return ws

    def get(self, sid: str | None) -> Optional[Workspace]:
        if not sid:
            return None
        with self._lock:
            ws = self._items.get(sid)
            if ws is None:
                return None
            if time.time() - ws.touched > self.ttl:
                del self._items[sid]
                return None
            ws.touch()
            self._items.move_to_end(sid)
            return ws

    def delete(self, sid: str) -> None:
        with self._lock:
            self._items.pop(sid, None)

    def _purge(self) -> None:
        now = time.time()
        for sid in [s for s, w in self._items.items() if now - w.touched > self.ttl]:
            del self._items[sid]

    def __len__(self) -> int:
        return len(self._items)
