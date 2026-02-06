"""Jupyter kernel integration for DartDB imports.

This module provides utilities to create and install a custom Jupyter kernel
that automatically enables dart.* imports.

Usage
-----
From command line::

    # Install the kernel (uses environment variables for config)
    python -m dartfs.kernel install

    # Install with explicit config
    python -m dartfs.kernel install --base-url http://localhost:8000 --token mytoken

    # Uninstall the kernel
    python -m dartfs.kernel uninstall

From Python::

    from dartfs.kernel import install_kernel, uninstall_kernel

    install_kernel(
        base_url="http://localhost:8000",
        token="mytoken",
    )

Environment Variables
---------------------
The kernel reads configuration from environment variables:

- DART_BASE_URL: DartDB server URL (default: http://localhost:8000)
- DART_TOKEN: Authentication token (optional)
- DART_SUBDBS: Comma-separated list of subdbs (default: prod)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def get_kernel_dir() -> Path:
    """Get the user's Jupyter kernel directory."""
    # Standard Jupyter kernel locations
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Jupyter" / "kernels"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", "")) / "jupyter" / "kernels"
    else:
        base = Path.home() / ".local" / "share" / "jupyter" / "kernels"

    return base / "python-dart"


def install_kernel(
    base_url: str | None = None,
    token: str | None = None,
    subdbs: list[str] | None = None,
    display_name: str = "Python (DartDB)",
) -> Path:
    """Install a Jupyter kernel with DartDB import support.

    Parameters
    ----------
    base_url : str, optional
        DartDB server URL. If not provided, kernel will use DART_BASE_URL
        environment variable at runtime.
    token : str, optional
        Authentication token. If not provided, kernel will use DART_TOKEN
        environment variable at runtime.
    subdbs : list[str], optional
        List of subdbs to search. If not provided, kernel will use DART_SUBDBS
        environment variable at runtime.
    display_name : str
        Display name for the kernel in Jupyter

    Returns
    -------
    Path
        Path to the installed kernel directory
    """
    kernel_dir = get_kernel_dir()
    kernel_dir.mkdir(parents=True, exist_ok=True)

    # Create the kernel startup script
    startup_script = kernel_dir / "dart_startup.py"
    startup_code = _generate_startup_code(base_url, token, subdbs)
    startup_script.write_text(startup_code)

    # Create kernel.json
    # We use ipykernel but inject our startup script
    kernel_json = {
        "argv": [
            sys.executable,
            "-m",
            "ipykernel_launcher",
            "-f",
            "{connection_file}",
        ],
        "display_name": display_name,
        "language": "python",
        "metadata": {
            "debugger": True,
        },
        "env": {
            "PYTHONSTARTUP": str(startup_script),
        },
    }

    # Add environment variables if provided
    if base_url:
        kernel_json["env"]["DART_BASE_URL"] = base_url
    if token:
        kernel_json["env"]["DART_TOKEN"] = token
    if subdbs:
        kernel_json["env"]["DART_SUBDBS"] = ",".join(subdbs)

    kernel_json_path = kernel_dir / "kernel.json"
    kernel_json_path.write_text(json.dumps(kernel_json, indent=2))

    # Create an IPython startup file for the kernel
    # PYTHONSTARTUP doesn't work with ipykernel, so we need a different approach
    # We'll create an IPython extension instead
    extension_script = kernel_dir / "dart_extension.py"
    extension_script.write_text(_generate_extension_code())

    # Update kernel.json to load the extension
    kernel_json["env"]["IPYTHONDIR"] = str(kernel_dir / "ipython")

    # Create IPython profile that loads our extension
    ipython_dir = kernel_dir / "ipython" / "profile_default" / "startup"
    ipython_dir.mkdir(parents=True, exist_ok=True)

    startup_file = ipython_dir / "00-dart-imports.py"
    startup_file.write_text(startup_code)

    # Rewrite kernel.json with IPYTHONDIR
    kernel_json_path.write_text(json.dumps(kernel_json, indent=2))

    print(f"Installed Jupyter kernel 'python-dart' at {kernel_dir}")
    print(f"Display name: {display_name}")
    print("\nTo use: Select 'Python (DartDB)' kernel in Jupyter")

    return kernel_dir


def _generate_startup_code(
    base_url: str | None,
    token: str | None,
    subdbs: list[str] | None,
) -> str:
    """Generate the startup script that installs the import hook."""
    return f'''"""DartDB import hook initialization for Jupyter kernel."""
import os

def _init_dart_imports():
    """Initialize DartDB imports."""
    try:
        from dartfs import configure_importer, install_importer

        # Get configuration from environment or defaults
        base_url = os.environ.get("DART_BASE_URL", {repr(base_url or "http://localhost:8000")})
        token = os.environ.get("DART_TOKEN", {repr(token) if token else "None"})
        subdbs_str = os.environ.get("DART_SUBDBS", {repr(",".join(subdbs)) if subdbs else '"prod"'})
        subdbs = [s.strip() for s in subdbs_str.split(",") if s.strip()]

        # Configure and install
        configure_importer(
            base_url=base_url,
            token=token if token and token != "None" else None,
            subdbs=subdbs,
        )
        install_importer()

        print(f"DartDB imports enabled: dart.<database>.<module>")
        print(f"  Server: {{base_url}}")
        print(f"  Subdbs: {{subdbs}}")

    except ImportError as e:
        print(f"Warning: Could not enable DartDB imports: {{e}}")
    except Exception as e:
        print(f"Warning: Error initializing DartDB imports: {{e}}")

_init_dart_imports()
del _init_dart_imports
'''


def _generate_extension_code() -> str:
    """Generate IPython extension code."""
    return '''"""IPython extension for DartDB imports."""

def load_ipython_extension(ipython):
    """Called when extension is loaded."""
    pass  # Startup script handles initialization
'''


def uninstall_kernel() -> bool:
    """Uninstall the DartDB Jupyter kernel.

    Returns
    -------
    bool
        True if kernel was removed, False if it didn't exist
    """
    import shutil

    kernel_dir = get_kernel_dir()

    if kernel_dir.exists():
        shutil.rmtree(kernel_dir)
        print(f"Removed Jupyter kernel from {kernel_dir}")
        return True
    else:
        print("DartDB kernel not installed")
        return False


def main():
    """Command-line interface for kernel management."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Manage DartDB Jupyter kernel",
        prog="python -m dartfs.kernel",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Install command
    install_parser = subparsers.add_parser("install", help="Install the kernel")
    install_parser.add_argument(
        "--base-url",
        help="DartDB server URL (default: from DART_BASE_URL or http://localhost:8000)",
    )
    install_parser.add_argument(
        "--token",
        help="Authentication token (default: from DART_TOKEN)",
    )
    install_parser.add_argument(
        "--subdbs",
        help="Comma-separated list of subdbs (default: from DART_SUBDBS or 'prod')",
    )
    install_parser.add_argument(
        "--name",
        default="Python (DartDB)",
        help="Display name for the kernel",
    )

    # Uninstall command
    subparsers.add_parser("uninstall", help="Uninstall the kernel")

    args = parser.parse_args()

    if args.command == "install":
        subdbs = args.subdbs.split(",") if args.subdbs else None
        install_kernel(
            base_url=args.base_url,
            token=args.token,
            subdbs=subdbs,
            display_name=args.name,
        )
    elif args.command == "uninstall":
        uninstall_kernel()


if __name__ == "__main__":
    main()
