"""Custom exceptions for DartDB fsspec filesystem."""


class DartFSError(Exception):
    """Base exception for DartFS errors."""


class DartAuthenticationError(DartFSError):
    """401 Unauthorized - invalid or missing token."""


class DartPermissionError(PermissionError, DartFSError):
    """403 Forbidden - no access to resource."""


class DartNotFoundError(FileNotFoundError, DartFSError):
    """404 Not Found - object doesn't exist."""


class DartIOError(IOError, DartFSError):
    """5xx - server error."""
