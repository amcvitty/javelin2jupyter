"""Buffered file object for DartDB fsspec filesystem."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fsspec.spec import AbstractBufferedFile

if TYPE_CHECKING:
    from .filesystem import DartFileSystem


class DartFile(AbstractBufferedFile):
    """File-like object for reading/writing DartDB objects.

    Supports read and write modes. Content is buffered in memory since
    the DartDB API doesn't support byte-range requests.
    """

    def __init__(
        self,
        fs: DartFileSystem,
        path: str,
        mode: str = "rb",
        block_size: int | None = None,
        autocommit: bool = True,
        cache_type: str = "all",
        **kwargs,
    ):
        # For read mode, we need to get the size first
        if "r" in mode:
            # Fetch the content to get size
            try:
                self._content = fs.cat_file(path)
                size = len(self._content)
            except Exception:
                self._content = b""
                size = 0
        else:
            self._content = None
            size = 0

        super().__init__(
            fs,
            path,
            mode=mode,
            block_size=block_size or fs.blocksize,
            autocommit=autocommit,
            cache_type=cache_type,
            size=size,
            **kwargs,
        )

    def _fetch_range(self, start: int, end: int) -> bytes:
        """Fetch file content from the API.

        DartDB doesn't support byte ranges, so we return from cached content.
        """
        if self._content is not None:
            return self._content[start:end]
        # Fallback to fetching
        data = self.fs.cat_file(self.path)
        return data[start:end]

    def _upload_chunk(self, final: bool = False) -> bool:
        """Upload the buffer to the API.

        Only uploads when final=True (on close).
        """
        if not final:
            return False

        data = self.buffer.getvalue()
        self.fs.pipe_file(self.path, data)
        return True
