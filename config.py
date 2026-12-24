"""Application configuration.

All tunable values live here so that behaviour can be changed without
touching business logic.  Values can be overridden with environment
variables (see ``Config.from_env``).
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Config:
    """Immutable application settings."""

    SECRET_KEY: str = field(default_factory=lambda: secrets.token_hex(32))
    MAX_UPLOAD_MB: int = 200
    ALLOWED_EXTENSIONS: tuple = (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".xls")
    MAX_WORKSPACES: int = 12          # simultaneous datasets kept in memory
    WORKSPACE_TTL_SECONDS: int = 6 * 3600
    UNDO_DEPTH: int = 8               # snapshots kept for the cleaning "undo"
    PREVIEW_ROWS: int = 10
    TABLE_PAGE_SIZE: int = 25
    SCATTER_MAX_POINTS: int = 20000   # larger samples are down-sampled
    KNN_MAX_ROWS: int = 20000         # KNN imputation guard
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"

    @property
    def MAX_CONTENT_LENGTH(self) -> int:  # noqa: N802 (Flask naming)
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Config":
        """Build a configuration, honouring ``DAP_*`` environment variables."""
        kwargs = {}
        if os.environ.get("DAP_SECRET_KEY"):
            kwargs["SECRET_KEY"] = os.environ["DAP_SECRET_KEY"]
        if os.environ.get("DAP_MAX_UPLOAD_MB"):
            kwargs["MAX_UPLOAD_MB"] = int(os.environ["DAP_MAX_UPLOAD_MB"])
        return cls(**kwargs)
