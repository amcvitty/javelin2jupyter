"""DartDB fsspec filesystem.

This module provides an fsspec-compatible filesystem that uses the
DartDB REST API as a backend. It allows standard file operations
(ls, cat, pipe, rm, open) against a DartDB database.

Example usage::

    import fsspec

    # Create filesystem instance
    fs = fsspec.filesystem(
        "dart",
        base_url="http://localhost:8000",
        database="mydb",
        token="your-jwt-token"
    )

    # List files
    fs.ls("path/to/directory")

    # Read file
    content = fs.cat("path/to/file.json")

    # Write file
    fs.pipe("path/to/new.json", b'{"key": "value"}')

    # Use with open()
    with fs.open("path/to/file.json", "r") as f:
        data = f.read()

    # URL-style access (useful for jupyter-fs)
    # Format: dart://host:port/database:subdbs/path/to/file
    with fsspec.open("dart://localhost:8000/mydb/path/to/file.json", "r") as f:
        data = f.read()

    # URL with subdbs (semicolon-separated, searched in order)
    with fsspec.open("dart://localhost:8000/mydb:prod;user/path/to/file.json", "r") as f:
        data = f.read()

    # URL with query parameters
    with fsspec.open("dart://localhost:8000/mydb:prod/file.json?token=xxx&subdb=dev", "r") as f:
        data = f.read()

    # Time-travel (read historical state)
    fs_old = fsspec.filesystem(
        "dart",
        base_url="http://localhost:8000",
        database="mydb",
        as_of="2024-01-01T00:00:00Z"
    )
"""

from fsspec import register_implementation

from .exceptions import (
    DartAuthenticationError,
    DartFSError,
    DartIOError,
    DartNotFoundError,
    DartPermissionError,
)
from .file import DartFile
from .filesystem import DartFileSystem

# Register the filesystem with fsspec
register_implementation("dart", DartFileSystem)

__all__ = [
    "DartFileSystem",
    "DartFile",
    "DartFSError",
    "DartAuthenticationError",
    "DartPermissionError",
    "DartNotFoundError",
    "DartIOError",
]
