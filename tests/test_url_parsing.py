"""Tests for DartFileSystem URL parsing."""

import pytest

from dartfs.filesystem import DartFileSystem


class TestGetKwargsFromUrls:
    """Tests for _get_kwargs_from_urls URL parsing."""

    def test_basic_url_with_port(self):
        """Test basic URL with host, port, database, and path."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/path/to/file.json"
        )
        assert result["base_url"] == "http://localhost:8000"
        assert result["database"] == "mydb"
        assert result["subdbs"] == ["prod"]
        assert result["path"] == "path/to/file.json"

    def test_url_without_port_defaults_to_8000(self):
        """Test that port defaults to 8000 when not specified."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost/mydb/path/to/file.json"
        )
        assert result["base_url"] == "http://localhost:8000"
        assert result["database"] == "mydb"
        assert result["path"] == "path/to/file.json"

    def test_url_with_single_subdb(self):
        """Test URL with explicit single subdb."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb:prod/path/to/file.json"
        )
        assert result["database"] == "mydb"
        assert result["subdbs"] == ["prod"]
        assert result["path"] == "path/to/file.json"

    def test_url_with_multiple_subdbs(self):
        """Test URL with multiple subdbs separated by semicolons."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb:prod;user;test/path/to/file.json"
        )
        assert result["database"] == "mydb"
        assert result["subdbs"] == ["prod", "user", "test"]
        assert result["path"] == "path/to/file.json"

    def test_url_with_empty_path(self):
        """Test URL with only database, no file path."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb"
        )
        assert result["database"] == "mydb"
        assert result["path"] == ""

    def test_url_with_trailing_slash_only(self):
        """Test URL with database and trailing slash."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/"
        )
        assert result["database"] == "mydb"
        assert result["path"] == ""

    def test_url_with_query_token(self):
        """Test URL with token in query string."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/file.json?token=secret123"
        )
        assert result["token"] == "secret123"
        assert result["path"] == "file.json"

    def test_url_with_query_subdb(self):
        """Test URL with subdb (write target) in query string."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/file.json?subdb=user"
        )
        assert result["subdb"] == "user"

    def test_url_with_query_as_of(self):
        """Test URL with as_of timestamp in query string."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/file.json?as_of=2024-01-01T00:00:00Z"
        )
        assert result["as_of"] == "2024-01-01T00:00:00Z"

    def test_url_with_multiple_query_params(self):
        """Test URL with multiple query parameters."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/file.json?token=abc&subdb=user&as_of=2024-01-01T00:00:00Z"
        )
        assert result["token"] == "abc"
        assert result["subdb"] == "user"
        assert result["as_of"] == "2024-01-01T00:00:00Z"

    def test_url_path_does_not_contain_full_url(self):
        """Test that path only contains the file path, not the full URL.

        This is a regression test - the path should be 'path/to/file.json',
        not 'dart://localhost:8000/mydb/path/to/file.json'.
        """
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/path/to/file.json"
        )
        assert result["path"] == "path/to/file.json"
        assert "dart://" not in result["path"]
        assert "localhost" not in result["path"]
        assert "mydb" not in result["path"]

    def test_url_with_nested_path(self):
        """Test URL with deeply nested file path."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb/a/b/c/d/e/file.json"
        )
        assert result["path"] == "a/b/c/d/e/file.json"

    def test_url_with_custom_host(self):
        """Test URL with non-localhost host."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://dartdb.example.com:9000/mydb/file.json"
        )
        assert result["base_url"] == "http://dartdb.example.com:9000"

    def test_url_with_ip_address(self):
        """Test URL with IP address instead of hostname."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://192.168.1.100:8000/mydb/file.json"
        )
        assert result["base_url"] == "http://192.168.1.100:8000"

    # Error cases

    def test_error_wrong_scheme(self):
        """Test that non-dart:// URLs raise ValueError."""
        with pytest.raises(ValueError, match="Expected dart://"):
            DartFileSystem._get_kwargs_from_urls("http://localhost:8000/mydb/file.json")

    def test_error_missing_host(self):
        """Test that URL without host raises ValueError."""
        with pytest.raises(ValueError, match="Host is required"):
            DartFileSystem._get_kwargs_from_urls("dart:///mydb/file.json")

    def test_error_missing_database(self):
        """Test that URL without database raises ValueError."""
        with pytest.raises(ValueError, match="Database name is required"):
            DartFileSystem._get_kwargs_from_urls("dart://localhost:8000/")

    def test_error_empty_database(self):
        """Test that empty database name raises ValueError."""
        with pytest.raises(ValueError, match="Database name cannot be empty"):
            DartFileSystem._get_kwargs_from_urls("dart://localhost:8000/:prod/file.json")

    def test_error_invalid_port(self):
        """Test that non-numeric port raises ValueError."""
        with pytest.raises(ValueError, match="Invalid port"):
            DartFileSystem._get_kwargs_from_urls("dart://localhost:notaport/mydb/file.json")

    def test_url_with_empty_subdbs_defaults_to_prod(self):
        """Test that empty subdbs string defaults to prod."""
        result = DartFileSystem._get_kwargs_from_urls(
            "dart://localhost:8000/mydb:/file.json"
        )
        assert result["subdbs"] == ["prod"]


class TestStripProtocol:
    """Tests for _strip_protocol URL stripping.

    fsspec calls _strip_protocol separately from _get_kwargs_from_urls.
    The _strip_protocol method must return only the file path portion,
    not the host/port/database parts.
    """

    def test_strip_protocol_returns_file_path_only(self):
        """Test that _strip_protocol returns only the file path, not host/db."""
        result = DartFileSystem._strip_protocol(
            "dart://localhost:8000/mydb/rates/reports/report_01.py"
        )
        assert result == "rates/reports/report_01.py"

    def test_strip_protocol_with_subdbs(self):
        """Test _strip_protocol with subdbs in database spec."""
        result = DartFileSystem._strip_protocol(
            "dart://localhost:8000/mydb:prod;user/path/to/file.json"
        )
        assert result == "path/to/file.json"

    def test_strip_protocol_empty_path(self):
        """Test _strip_protocol with no file path."""
        result = DartFileSystem._strip_protocol(
            "dart://localhost:8000/mydb"
        )
        assert result == ""

    def test_strip_protocol_root_path(self):
        """Test _strip_protocol with trailing slash only."""
        result = DartFileSystem._strip_protocol(
            "dart://localhost:8000/mydb/"
        )
        assert result == ""

    def test_strip_protocol_nested_path(self):
        """Test _strip_protocol with deeply nested path."""
        result = DartFileSystem._strip_protocol(
            "dart://localhost:8000/sourcedb/rates/reports/report_01.py"
        )
        assert result == "rates/reports/report_01.py"

    def test_strip_protocol_without_port(self):
        """Test _strip_protocol when port is omitted."""
        result = DartFileSystem._strip_protocol(
            "dart://localhost/mydb/file.json"
        )
        assert result == "file.json"
