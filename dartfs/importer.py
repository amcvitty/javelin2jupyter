"""Dart import hook for loading Python modules from DartDB.

This module provides a Python import hook that allows importing modules
directly from a DartDB server using the `dart` package prefix.

Usage
-----
First, configure and install the import hook::

    from dartfs.importer import install, configure

    # Configure the DartDB connection
    configure(
        base_url="http://localhost:8000",
        token="your-jwt-token",  # optional
        subdbs=["prod"],  # optional, defaults to ["prod"]
    )

    # Install the import hook
    install()

Then you can import modules from DartDB::

    # Import structure: dart.<database>.<path>.<to>.<module>
    import dart.mydb.utils.helpers
    from dart.mydb.models import User

    # The module path maps to: /utils/helpers.py in database "mydb"

Notes
-----
- The first component after `dart` is the database name
- Remaining components form the path within that database
- Looks for both `path.py` and `path/__init__.py`
- Modules are cached in sys.modules like normal imports
"""

from __future__ import annotations

import sys
import types
from importlib.abc import Loader, MetaPathFinder
from importlib.machinery import ModuleSpec
from typing import Sequence

import requests


class DartImportConfig:
    """Configuration for the Dart import hook."""

    def __init__(self):
        self.base_url: str = "http://localhost:8000"
        self.token: str | None = None
        self.subdbs: list[str] = ["prod"]
        self._session: requests.Session | None = None

    def get_session(self) -> requests.Session:
        """Get or create a requests session with auth configured."""
        if self._session is None:
            self._session = requests.Session()
            if self.token:
                self._session.headers["Authorization"] = f"Bearer {self.token}"
        return self._session

    def reset_session(self):
        """Reset the session (call after changing token)."""
        if self._session:
            self._session.close()
        self._session = None


# Global configuration instance
_config = DartImportConfig()


def configure(
    base_url: str | None = None,
    token: str | None = None,
    subdbs: list[str] | None = None,
):
    """Configure the Dart import hook.

    Parameters
    ----------
    base_url : str, optional
        Base URL of the DartDB server (e.g., "http://localhost:8000")
    token : str, optional
        Bearer token for authentication
    subdbs : list[str], optional
        List of subdbs to search when fetching modules

    Examples
    --------
    >>> from dartfs.importer import configure, install
    >>> configure(base_url="http://localhost:8000", token="mytoken")
    >>> install()
    >>> import dart.mydb.mymodule
    """
    if base_url is not None:
        _config.base_url = base_url.rstrip("/")
    if token is not None:
        _config.token = token
        _config.reset_session()
    if subdbs is not None:
        _config.subdbs = subdbs


class DartModuleLoader(Loader):
    """Loader that fetches Python source from DartDB and executes it."""

    def __init__(self, database: str, path: str, source: str, is_package: bool):
        self.database = database
        self.path = path
        self.source = source
        self.is_package = is_package

    def create_module(self, spec: ModuleSpec) -> types.ModuleType | None:
        """Use default module creation semantics."""
        return None

    def exec_module(self, module: types.ModuleType) -> None:
        """Execute the module code in the module's namespace."""
        # Set package info for proper relative imports
        if self.is_package:
            module.__path__ = []  # Packages need __path__
            module.__package__ = module.__name__
        else:
            # For non-packages, __package__ is the parent
            parts = module.__name__.rsplit(".", 1)
            module.__package__ = parts[0] if len(parts) > 1 else ""

        # Set the virtual file path for tracebacks
        module.__file__ = f"dart://{_config.base_url}/{self.database}/{self.path}"
        module.__loader__ = self

        # Compile and execute the source
        code = compile(self.source, module.__file__, "exec")
        exec(code, module.__dict__)


class DartNamespaceLoader(Loader):
    """Loader for namespace packages (dart, dart.database)."""

    def __init__(self, name: str):
        self.name = name

    def create_module(self, spec: ModuleSpec) -> types.ModuleType | None:
        return None

    def exec_module(self, module: types.ModuleType) -> None:
        module.__path__ = []
        module.__package__ = module.__name__
        module.__file__ = None


class DartFinder(MetaPathFinder):
    """Meta path finder for dart.* imports.

    This finder intercepts imports starting with 'dart.' and attempts to
    load them from a DartDB server.

    Import resolution:
    - `import dart` -> namespace package
    - `import dart.mydb` -> namespace package for database
    - `import dart.mydb.foo` -> looks for foo.py or foo/__init__.py
    - `import dart.mydb.foo.bar` -> looks for foo/bar.py or foo/bar/__init__.py
    """

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: types.ModuleType | None = None,
    ) -> ModuleSpec | None:
        """Find a module spec for the given import.

        Parameters
        ----------
        fullname : str
            Fully qualified module name (e.g., "dart.mydb.utils.helpers")
        path : Sequence[str] | None
            Parent package's __path__ (not used for meta path finders)
        target : ModuleType | None
            Target module for reload (not used)

        Returns
        -------
        ModuleSpec | None
            A ModuleSpec if we can handle this import, None otherwise
        """
        if not fullname.startswith("dart"):
            return None

        parts = fullname.split(".")

        # Handle "dart" package itself
        if len(parts) == 1:
            return ModuleSpec(
                fullname,
                DartNamespaceLoader(fullname),
                is_package=True,
            )

        # Handle "dart.<database>" - namespace package for the database
        if len(parts) == 2:
            return ModuleSpec(
                fullname,
                DartNamespaceLoader(fullname),
                is_package=True,
            )

        # Handle "dart.<database>.<path>..." - actual module lookup
        database = parts[1]
        module_path_parts = parts[2:]

        # Try to fetch the module from DartDB
        source, is_package = self._fetch_module(database, module_path_parts)

        if source is not None:
            path_str = "/".join(module_path_parts)
            loader = DartModuleLoader(database, path_str, source, is_package)
            return ModuleSpec(
                fullname,
                loader,
                is_package=is_package,
            )

        return None

    def _fetch_module(
        self, database: str, path_parts: list[str]
    ) -> tuple[str | None, bool]:
        """Fetch module source from DartDB.

        Tries both:
        1. path/to/module.py (regular module)
        2. path/to/module/__init__.py (package)

        Parameters
        ----------
        database : str
            Database name
        path_parts : list[str]
            Path components (e.g., ["utils", "helpers"])

        Returns
        -------
        tuple[str | None, bool]
            (source_code, is_package) or (None, False) if not found
        """
        session = _config.get_session()
        base_url = _config.base_url
        subdbs = ",".join(_config.subdbs)

        # Try as regular module first: path/to/module.py
        module_path = "/".join(path_parts) + ".py"
        url = f"{base_url}/databases/{database}/objects/{module_path}"

        try:
            response = session.get(url, params={"subdbs": subdbs})
            if response.status_code == 200:
                data = response.json()
                source = self._extract_source(data)
                if source is not None:
                    return source, False
        except requests.RequestException:
            pass

        # Try as package: path/to/module/__init__.py
        package_path = "/".join(path_parts) + "/__init__.py"
        url = f"{base_url}/databases/{database}/objects/{package_path}"

        try:
            response = session.get(url, params={"subdbs": subdbs})
            if response.status_code == 200:
                data = response.json()
                source = self._extract_source(data)
                if source is not None:
                    return source, True
        except requests.RequestException:
            pass

        return None, False

    def _extract_source(self, data: dict) -> str | None:
        """Extract Python source code from DartDB response.

        Parameters
        ----------
        data : dict
            Response from DartDB objects endpoint

        Returns
        -------
        str | None
            Source code string, or None if not valid Python source
        """
        value = data.get("value")
        content_type = data.get("content_type", "")

        # Handle different value formats
        if isinstance(value, dict) and "content" in value:
            return value["content"]
        elif isinstance(value, str):
            return value

        return None


# Global finder instance
_finder: DartFinder | None = None


def install():
    """Install the Dart import hook.

    After calling this, you can import modules from DartDB using::

        import dart.database.path.to.module

    The hook is installed at the beginning of sys.meta_path to ensure
    it's checked before the standard finders.

    Examples
    --------
    >>> from dartfs.importer import configure, install
    >>> configure(base_url="http://localhost:8000")
    >>> install()
    >>> import dart.mydb.mymodule  # Fetches from DartDB
    """
    global _finder

    if _finder is not None:
        return  # Already installed

    _finder = DartFinder()
    sys.meta_path.insert(0, _finder)


def uninstall():
    """Uninstall the Dart import hook.

    This removes the hook from sys.meta_path. Already-imported modules
    remain in sys.modules.

    Examples
    --------
    >>> from dartfs.importer import install, uninstall
    >>> install()
    >>> import dart.mydb.mymodule
    >>> uninstall()  # No more dart imports will work
    """
    global _finder

    if _finder is None:
        return  # Not installed

    try:
        sys.meta_path.remove(_finder)
    except ValueError:
        pass  # Already removed

    _finder = None


def clear_cache(prefix: str | None = None):
    """Clear cached dart modules from sys.modules.

    Parameters
    ----------
    prefix : str, optional
        Only clear modules starting with this prefix.
        If None, clears all dart.* modules.

    Examples
    --------
    >>> clear_cache()  # Clear all dart modules
    >>> clear_cache("dart.mydb")  # Clear only mydb modules
    """
    if prefix is None:
        prefix = "dart."

    to_remove = [name for name in sys.modules if name.startswith(prefix)]
    for name in to_remove:
        del sys.modules[name]


def is_installed() -> bool:
    """Check if the Dart import hook is currently installed.

    Returns
    -------
    bool
        True if installed, False otherwise
    """
    return _finder is not None and _finder in sys.meta_path
