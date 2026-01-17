"""DartDB fsspec filesystem implementation."""

from __future__ import annotations

import json
from typing import Any

import requests
from fsspec import AbstractFileSystem

from .exceptions import (
    DartAuthenticationError,
    DartIOError,
    DartNotFoundError,
    DartPermissionError,
)
from .file import DartFile


class DartFileSystem(AbstractFileSystem):
    """fsspec filesystem backed by DartDB REST API.

    This filesystem allows standard file operations (ls, cat, pipe, rm, open)
    against a DartDB database via its REST API.

    Parameters
    ----------
    base_url : str
        Base URL of the DartDB REST API (e.g., "http://localhost:8000")
    database : str
        Name of the database to use
    subdbs : list[str] | None
        List of subdbs to search when reading, in order of priority.
        Defaults to ["prod"].
    subdb : str | None
        Target subdb for writes. Defaults to "prod".
    as_of : str | None
        ISO timestamp for time-travel queries (read historical state)
    token : str | None
        Bearer token for authentication

    Examples
    --------
    >>> import fsspec
    >>> fs = fsspec.filesystem("dart", base_url="http://localhost:8000", database="mydb")
    >>> fs.ls("")
    ['config/', 'data/']
    >>> content = fs.cat("config/settings.json")
    >>> fs.pipe("data/new.json", b'{"key": "value"}')

    URL-style access (for jupyter-fs):
    >>> # Format: dart://host:port/database:subdbs/path
    >>> with fsspec.open("dart://localhost:8000/mydb/file.json") as f:
    ...     data = f.read()
    >>> # With multiple subdbs (searched in order):
    >>> with fsspec.open("dart://localhost:8000/mydb:prod;user/file.json") as f:
    ...     data = f.read()
    """

    protocol = "dart"

    def __init__(
        self,
        base_url: str,
        database: str,
        subdbs: list[str] | None = None,
        subdb: str | None = None,
        as_of: str | None = None,
        token: str | None = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.base_url = base_url.rstrip("/")
        self.database = database
        self.subdbs = subdbs or ["prod"]
        self.subdb = subdb or "prod"
        self.as_of = as_of
        self.token = token
        self._session = requests.Session()
        if token:
            self._session.headers["Authorization"] = f"Bearer {token}"

    @classmethod
    def _get_kwargs_from_urls(cls, path: str) -> dict[str, Any]:
        """Parse dart:// URL into filesystem kwargs.

        URL format:
            dart://host:port/database:subdbs/path/to/file

        Where:
        - host:port - server address (port defaults to 8000)
        - database - database name (required)
        - subdbs - semicolon-separated list of subdbs to search (optional, defaults to "prod")
        - path/to/file - the file path within the database

        Examples:
        - dart://localhost:8000/mydb/path/to/file.json
        - dart://localhost:8000/mydb:prod/path/to/file.json
        - dart://localhost:8000/mydb:prod;user/path/to/file.json
        - dart://localhost/mydb:prod;user/path/to/file.json  (port defaults to 8000)

        Query parameters are supported:
        - ?token=xxx - authentication token
        - ?subdb=xxx - target subdb for writes
        - ?as_of=2024-01-01T00:00:00Z - time-travel queries

        Parameters
        ----------
        path : str
            The full URL (e.g., "dart://localhost:8000/mydb:prod;user/path/file.json")

        Returns
        -------
        dict
            Dictionary with 'base_url', 'database', 'subdbs', and file 'path',
            plus any query parameters
        """
        from urllib.parse import parse_qs, urlparse

        # Parse the URL
        parsed = urlparse(path)

        if parsed.scheme != "dart":
            raise ValueError(f"Expected dart:// URL, got {parsed.scheme}://")

        # Extract host and port from netloc
        netloc = parsed.netloc
        if ":" in netloc:
            host, port_str = netloc.rsplit(":", 1)
            try:
                port = int(port_str)
            except ValueError:
                raise ValueError(f"Invalid port: {port_str}")
        else:
            host = netloc
            port = 8000  # Default port

        if not host:
            raise ValueError("Host is required in dart:// URL")

        # Build base_url
        base_url = f"http://{host}:{port}"

        # Parse path: first segment is database[:subdbs], rest is file path
        url_path = parsed.path.lstrip("/")
        if not url_path:
            raise ValueError("Database name is required in path (e.g., dart://host/dbname/...)")

        path_parts = url_path.split("/", 1)
        db_spec = path_parts[0]
        file_path = path_parts[1] if len(path_parts) > 1 else ""

        # Parse database:subdbs
        if ":" in db_spec:
            database, subdbs_str = db_spec.split(":", 1)
            subdbs = subdbs_str.split(";") if subdbs_str else ["prod"]
        else:
            database = db_spec
            subdbs = ["prod"]

        if not database:
            raise ValueError("Database name cannot be empty")

        # Parse query parameters
        query_params = parse_qs(parsed.query)
        kwargs = {
            "base_url": base_url,
            "database": database,
            "subdbs": subdbs,
            "path": file_path,
        }

        # Add optional parameters from query string
        if "token" in query_params:
            kwargs["token"] = query_params["token"][0]
        if "subdb" in query_params:
            kwargs["subdb"] = query_params["subdb"][0]
        if "as_of" in query_params:
            kwargs["as_of"] = query_params["as_of"][0]

        return kwargs

    @classmethod
    def _strip_protocol(cls, path: str) -> str:
        """Strip protocol and connection info from URL, returning only file path.

        fsspec calls this method separately from _get_kwargs_from_urls to get
        the file path for operations like open(), cat(), etc.

        Parameters
        ----------
        path : str
            Full URL like "dart://host:port/database/path/to/file"

        Returns
        -------
        str
            Just the file path portion (e.g., "path/to/file")
        """
        # If it doesn't look like a dart:// URL, return as-is
        if not path.startswith("dart://"):
            return path

        # Reuse _get_kwargs_from_urls to parse the URL consistently
        try:
            kwargs = cls._get_kwargs_from_urls(path)
            return kwargs.get("path", "")
        except ValueError:
            # If parsing fails, fall back to parent behavior
            return super()._strip_protocol(path)

    def _handle_response(self, response: requests.Response) -> dict[str, Any]:
        """Handle HTTP response, raising appropriate exceptions for errors."""
        if response.status_code == 401:
            raise DartAuthenticationError("Authentication failed")
        if response.status_code == 403:
            raise DartPermissionError(f"Permission denied: {response.text}")
        if response.status_code == 404:
            raise DartNotFoundError(f"Not found: {response.text}")
        if response.status_code >= 500:
            raise DartIOError(f"Server error: {response.status_code} {response.text}")
        if response.status_code >= 400:
            response.raise_for_status()
        return response.json() if response.content else {}

    def ls(self, path: str, detail: bool = True, **kwargs) -> list[dict | str]:
        """List directory contents.

        Parameters
        ----------
        path : str
            Directory path to list
        detail : bool
            If True, return list of dicts with file info. If False, return list of paths.

        Returns
        -------
        list
            List of file info dicts or paths
        """
        # Normalize path - remove leading/trailing slashes for API
        path = path.strip("/")

        # Build request params
        params = {"children": "true"}
        if path:
            params["prefix"] = path + "/" if not path.endswith("/") else path
        if self.as_of:
            params["as_of"] = self.as_of

        url = f"{self.base_url}/databases/{self.database}/keys"
        response = self._session.get(url, params=params)
        data = self._handle_response(response)

        keys = data.get("keys", [])

        if detail:
            result = []
            for key in keys:
                info = {
                    "name": key["path"].rstrip("/"),
                    "size": key.get("size", 0),
                    "type": "directory" if key.get("is_directory") else "file",
                }
                if key.get("content_type"):
                    info["content_type"] = key["content_type"]
                if key.get("version"):
                    info["version"] = key["version"]
                if key.get("valid_from"):
                    info["valid_from"] = key["valid_from"]
                if key.get("created_by"):
                    info["created_by"] = key["created_by"]
                if key.get("subdb"):
                    info["subdb"] = key["subdb"]
                result.append(info)
            return result
        else:
            return [key["path"].rstrip("/") for key in keys]

    def info(self, path: str, **kwargs) -> dict:
        """Get info about a single path.

        Parameters
        ----------
        path : str
            Path to get info for

        Returns
        -------
        dict
            File/directory info
        """
        path = path.strip("/")
        if not path:
            # Root directory
            return {"name": "", "size": 0, "type": "directory"}

        # Get parent directory listing and find our entry
        parent = "/".join(path.split("/")[:-1])
        try:
            entries = self.ls(parent, detail=True)
        except DartNotFoundError:
            raise DartNotFoundError(f"Path not found: {path}")

        for entry in entries:
            if entry["name"].rstrip("/") == path or entry["name"] == path + "/":
                return entry

        # Not found in parent listing - might be a file we need to fetch directly
        try:
            self.cat_file(path)
            # If we can read it, it exists as a file
            return {"name": path, "size": 0, "type": "file"}
        except DartNotFoundError:
            raise DartNotFoundError(f"Path not found: {path}")

    def cat_file(self, path: str, start: int | None = None, end: int | None = None, **kwargs) -> bytes:
        """Read file content.

        Parameters
        ----------
        path : str
            Path to read
        start : int | None
            Start byte offset (not supported by API, applied client-side)
        end : int | None
            End byte offset (not supported by API, applied client-side)

        Returns
        -------
        bytes
            File content
        """
        path = path.strip("/")

        params = {"subdbs": ",".join(self.subdbs)}
        if self.as_of:
            params["as_of"] = self.as_of

        url = f"{self.base_url}/databases/{self.database}/objects/{path}"
        response = self._session.get(url, params=params)
        data = self._handle_response(response)

        value = data.get("value")
        content_type = data.get("content_type", "application/json")

        # Convert value back to bytes
        if isinstance(value, dict) and "content" in value:
            content = value["content"]
            if content_type == "application/octet-stream":
                import base64
                result = base64.b64decode(content)
            else:
                result = content.encode("utf-8")
        elif isinstance(value, str):
            result = value.encode("utf-8")
        else:
            result = json.dumps(value).encode("utf-8")

        # Apply byte range if requested
        if start is not None or end is not None:
            result = result[start:end]

        return result

    def pipe_file(self, path: str, value: bytes, **kwargs) -> None:
        """Write bytes to a file.

        Parameters
        ----------
        path : str
            Path to write
        value : bytes
            Content to write
        """
        path = path.strip("/")

        # Try to parse as JSON
        try:
            parsed_value = json.loads(value.decode("utf-8"))
            content_type = "application/json"
        except (json.JSONDecodeError, UnicodeDecodeError):
            # Store as dict with content field
            try:
                parsed_value = {"content": value.decode("utf-8")}
                content_type = "text/plain"
            except UnicodeDecodeError:
                import base64
                parsed_value = {"content": base64.b64encode(value).decode("ascii")}
                content_type = "application/octet-stream"

        url = f"{self.base_url}/databases/{self.database}/objects/{path}"
        payload = {
            "value": parsed_value,
            "subdb": self.subdb,
            "content_type": content_type,
        }

        response = self._session.put(url, json=payload)
        self._handle_response(response)

    def _rm(self, path: str) -> None:
        """Delete a file.

        Parameters
        ----------
        path : str
            Path to delete
        """
        path = path.strip("/")

        url = f"{self.base_url}/databases/{self.database}/objects/{path}"
        params = {"subdb": self.subdb}

        response = self._session.delete(url, params=params)
        self._handle_response(response)

    def cp_file(self, path1: str, path2: str, **kwargs) -> None:
        """Copy a file from one location to another.

        Parameters
        ----------
        path1 : str
            Source path
        path2 : str
            Destination path
        """
        # Read the source file and write to destination
        content = self.cat_file(path1)
        self.pipe_file(path2, content)

    def mkdir(self, path: str, create_parents: bool = True, **kwargs) -> None:
        """Create a directory.

        In DartDB, directories are implicit (created when files are added),
        so this is a no-op.
        """
        pass

    def makedirs(self, path: str, exist_ok: bool = False) -> None:
        """Create directory and parents.

        In DartDB, directories are implicit, so this is a no-op.
        """
        pass

    def _open(
        self,
        path: str,
        mode: str = "rb",
        block_size: int | None = None,
        autocommit: bool = True,
        cache_options: dict | None = None,
        **kwargs,
    ) -> DartFile:
        """Open a file for reading or writing.

        Parameters
        ----------
        path : str
            Path to open
        mode : str
            File mode ("rb", "wb", "r", "w")
        block_size : int | None
            Block size for buffering
        autocommit : bool
            Auto-commit writes on close

        Returns
        -------
        DartFile
            File-like object
        """
        return DartFile(
            self,
            path,
            mode=mode,
            block_size=block_size,
            autocommit=autocommit,
            **(cache_options or {}),
            **kwargs,
        )

    # Custom methods for DartDB-specific features

    def history(self, path: str, subdb: str | None = None) -> list[dict]:
        """Get version history for a file.

        Parameters
        ----------
        path : str
            Path to get history for
        subdb : str | None
            Filter by subdb

        Returns
        -------
        list[dict]
            List of version info dicts
        """
        path = path.strip("/")

        url = f"{self.base_url}/databases/{self.database}/objects/{path}/history"
        params = {}
        if subdb:
            params["subdb"] = subdb

        response = self._session.get(url, params=params)
        data = self._handle_response(response)

        return data.get("versions", [])

    def read_version(self, path: str, version: int) -> bytes:
        """Read a specific version of a file.

        Parameters
        ----------
        path : str
            Path to read
        version : int
            Version number to read

        Returns
        -------
        bytes
            File content at that version
        """
        path = path.strip("/")

        url = f"{self.base_url}/databases/{self.database}/objects/{path}"
        params = {"version": str(version), "subdbs": ",".join(self.subdbs)}

        response = self._session.get(url, params=params)
        data = self._handle_response(response)

        value = data.get("value")
        content_type = data.get("content_type", "application/json")

        # Convert value back to bytes (same logic as cat_file)
        if isinstance(value, dict) and "content" in value:
            content = value["content"]
            if content_type == "application/octet-stream":
                import base64
                return base64.b64decode(content)
            else:
                return content.encode("utf-8")
        elif isinstance(value, str):
            return value.encode("utf-8")
        else:
            return json.dumps(value).encode("utf-8")
