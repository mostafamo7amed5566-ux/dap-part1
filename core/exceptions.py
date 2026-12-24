"""Domain-specific exceptions.

Every exception carries a message that is safe to show to the end user.
Routes translate them into friendly flash messages / JSON errors.
"""


class DataPlatformError(Exception):
    """Base class for all expected (user-facing) errors."""

    status_code = 400


class NoDatasetError(DataPlatformError):
    """Raised when a page needs a dataset but none has been uploaded."""

    status_code = 409


class UnsupportedFileError(DataPlatformError):
    """Raised when the uploaded file type or content cannot be read."""


class InvalidOperationError(DataPlatformError):
    """Raised when the requested operation or its parameters are invalid."""
