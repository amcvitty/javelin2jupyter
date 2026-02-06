# dart2jupyter

JupyterLab with DartDB file system integration.

This package provides two ways to access Python code stored in DartDB:

1. **fsspec filesystem** - Read/write files using standard filesystem APIs
2. **Import hook** - Import Python modules directly with `import dart.mydb.module`

## Installation

```bash
pip install -e .
```

## Quick Start

### Option 1: Jupyter Kernel (Recommended)

Install a Jupyter kernel that automatically enables dart imports:

```bash
python -m dartfs.kernel install --base-url http://localhost:8000
```

Then in Jupyter, select the **"Python (DartDB)"** kernel. You can immediately use:

```python
# No setup needed - imports work automatically!
import dart.mydb.utils.helpers
from dart.mydb.models import User
```

### Option 2: Manual Setup

```python
from dartfs import configure_importer, install_importer

# Configure and install the import hook
configure_importer(
    base_url="http://localhost:8000",
    token="your-jwt-token",  # optional
)
install_importer()

# Now import from DartDB
import dart.mydb.utils.helpers
```

## Import Hook

The import hook allows you to import Python modules directly from DartDB using a special `dart.*` prefix.

### Import Syntax

```
dart.<database>.<path>.<to>.<module>
```

| Import Statement | Fetches From DartDB |
|------------------|---------------------|
| `import dart.mydb.utils` | `/utils.py` or `/utils/__init__.py` in database `mydb` |
| `import dart.mydb.models.user` | `/models/user.py` in database `mydb` |
| `from dart.mydb.lib import helper` | `/lib.py` or `/lib/__init__.py` in database `mydb` |

### Configuration

Configure via Python:

```python
from dartfs import configure_importer

configure_importer(
    base_url="http://localhost:8000",  # DartDB server URL
    token="your-token",                 # Bearer token (optional)
    subdbs=["prod", "dev"],            # Subdbs to search (optional)
)
```

Or via environment variables (used by the Jupyter kernel):

| Variable | Description | Default |
|----------|-------------|---------|
| `DART_BASE_URL` | DartDB server URL | `http://localhost:8000` |
| `DART_TOKEN` | Authentication token | None |
| `DART_SUBDBS` | Comma-separated subdbs | `prod` |

### Utility Functions

```python
from dartfs import (
    install_importer,      # Install the import hook
    uninstall_importer,    # Remove the import hook
    is_importer_installed, # Check if hook is active
    clear_importer_cache,  # Clear cached modules (for reloading)
)

# Clear all cached dart modules
clear_importer_cache()

# Clear only modules from a specific database
clear_importer_cache("dart.mydb")
```

## Jupyter Kernel Management

### Install

```bash
# Basic install
python -m dartfs.kernel install

# With configuration
python -m dartfs.kernel install \
    --base-url http://localhost:8000 \
    --token mytoken \
    --subdbs prod,dev \
    --name "Python (DartDB Prod)"
```

### Uninstall

```bash
python -m dartfs.kernel uninstall
```

### From Python

```python
from dartfs import install_kernel, uninstall_kernel

install_kernel(
    base_url="http://localhost:8000",
    token="your-token",
    subdbs=["prod"],
    display_name="Python (DartDB)",
)

uninstall_kernel()
```

## fsspec Filesystem

The package also provides an fsspec-compatible filesystem for file operations.

### Basic Usage

```python
import fsspec

fs = fsspec.filesystem(
    "dart",
    base_url="http://localhost:8000",
    database="mydb",
    token="your-jwt-token",
)

# List files
fs.ls("path/to/directory")

# Read file
content = fs.cat("path/to/file.py")

# Write file
fs.pipe("path/to/new.py", b'print("hello")')

# Open file
with fs.open("path/to/file.py", "r") as f:
    data = f.read()
```

### URL-Style Access

```python
import fsspec

# Format: dart://host:port/database/path/to/file
with fsspec.open("dart://localhost:8000/mydb/utils/helpers.py", "r") as f:
    code = f.read()

# With subdbs (semicolon-separated)
with fsspec.open("dart://localhost:8000/mydb:prod;dev/file.py", "r") as f:
    code = f.read()
```

### Time Travel

Read historical versions of files:

```python
fs = fsspec.filesystem(
    "dart",
    base_url="http://localhost:8000",
    database="mydb",
    as_of="2024-01-01T00:00:00Z",
)

# Read file as it existed on Jan 1, 2024
content = fs.cat("config/settings.json")

# Get version history
versions = fs.history("config/settings.json")

# Read specific version
old_content = fs.read_version("config/settings.json", version=2)
```

## API Reference

### Import Hook Functions

| Function | Description |
|----------|-------------|
| `configure_importer(base_url, token, subdbs)` | Configure the DartDB connection |
| `install_importer()` | Install the import hook into `sys.meta_path` |
| `uninstall_importer()` | Remove the import hook |
| `is_importer_installed()` | Check if the hook is active |
| `clear_importer_cache(prefix)` | Clear cached modules from `sys.modules` |

### Kernel Functions

| Function | Description |
|----------|-------------|
| `install_kernel(base_url, token, subdbs, display_name)` | Install Jupyter kernel |
| `uninstall_kernel()` | Remove Jupyter kernel |

### Filesystem Classes

| Class | Description |
|-------|-------------|
| `DartFileSystem` | fsspec filesystem for DartDB |
| `DartFile` | File-like object for reading/writing |

### Exceptions

| Exception | Description |
|-----------|-------------|
| `DartFSError` | Base exception for all DartFS errors |
| `DartAuthenticationError` | Authentication failed (401) |
| `DartPermissionError` | Permission denied (403) |
| `DartNotFoundError` | Resource not found (404) |
| `DartIOError` | Server or I/O error (5xx) |
