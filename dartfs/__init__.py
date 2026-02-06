"""DartDB fsspec filesystem and import hook.

This module provides:
1. An fsspec-compatible filesystem that uses the DartDB REST API as a backend
2. A Python import hook for loading modules directly from DartDB

Filesystem Example
------------------
::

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

Import Hook Example
-------------------
::

    from dartfs import configure_importer, install_importer

    # Configure the DartDB connection
    configure_importer(
        base_url="http://localhost:8000",
        token="your-jwt-token",
    )

    # Install the import hook
    install_importer()

    # Now you can import from DartDB!
    # Format: dart.<database>.<path>.<module>
    import dart.mydb.utils.helpers
    from dart.mydb.models import User

    # The path maps to: /utils/helpers.py in database "mydb"

Jupyter Kernel
--------------
Install a Jupyter kernel that automatically enables dart imports::

    python -m dartfs.kernel install --base-url http://localhost:8000

Then select "Python (DartDB)" kernel in Jupyter.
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
from .importer import (
    clear_cache as clear_importer_cache,
    configure as configure_importer,
    install as install_importer,
    is_installed as is_importer_installed,
    uninstall as uninstall_importer,
)
from .kernel import install_kernel, uninstall_kernel

# Register the filesystem with fsspec
register_implementation("dart", DartFileSystem)

__all__ = [
    # Filesystem
    "DartFileSystem",
    "DartFile",
    # Exceptions
    "DartFSError",
    "DartAuthenticationError",
    "DartPermissionError",
    "DartNotFoundError",
    "DartIOError",
    # Import hook
    "configure_importer",
    "install_importer",
    "uninstall_importer",
    "is_importer_installed",
    "clear_importer_cache",
    # Jupyter kernel
    "install_kernel",
    "uninstall_kernel",
]
