#!/usr/bin/env python
"""Start JupyterLab with dartfs pre-loaded.

This script registers the dart:// protocol with fsspec before launching JupyterLab,
making it available for use with jupyter-fs and notebooks.
"""

import sys

# Import and register dartfs
try:
    import dartfs
    print("✓ DartDB filesystem registered (dart:// protocol available)")
except ImportError as e:
    print(f"✗ Failed to import dartfs: {e}")
    sys.exit(1)

# Launch JupyterLab
from jupyterlab.labapp import main

if __name__ == "__main__":
    sys.exit(main())
