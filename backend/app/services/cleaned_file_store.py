"""Bounded, TTL-expiring in-memory store for cleaned output files."""

from dataclasses import dataclass
from functools import lru_cache
import secrets
import threading
import time

from app.core.config import Settings, get_settings


from app.services.file_validation import CleanedFileTooLargeError


@dataclass(frozen=True)
class StoredCleanedFile:
    """Ephemeral cleaned image entry held only in memory for download."""

    token: str
    filename: str
    mime_type: str
    content: bytes
    created_at: float
    expires_at: float


class CleanedFileStore:
    """Thread-safe, memory-bounded store for downloadable cleaned images."""

    def __init__(
        self,
        *,
        ttl_seconds: int = 600,
        max_items: int = 32,
        max_total_bytes: int = 128 * 1024 * 1024,
    ) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_items = max_items
        self._max_total_bytes = max_total_bytes
        self._lock = threading.Lock()
        self._entries: dict[str, StoredCleanedFile] = {}

    def _purge_expired_locked(self, now: float) -> None:
        expired_tokens = [
            token for token, entry in self._entries.items() if entry.expires_at <= now
        ]
        for token in expired_tokens:
            del self._entries[token]

    def _current_total_bytes_locked(self) -> int:
        return sum(len(entry.content) for entry in self._entries.values())

    def put(
        self,
        *,
        filename: str,
        mime_type: str,
        content: bytes,
    ) -> StoredCleanedFile:
        """Store cleaned bytes under an opaque random token and return the entry."""
        now = time.monotonic()
        token = secrets.token_urlsafe(32)
        entry = StoredCleanedFile(
            token=token,
            filename=filename,
            mime_type=mime_type,
            content=content,
            created_at=now,
            expires_at=now + self._ttl_seconds,
        )

        if len(content) > self._max_total_bytes:
            raise CleanedFileTooLargeError(len(content), self._max_total_bytes)

        with self._lock:
            self._purge_expired_locked(now)

            # Evict oldest entries if item count or byte budget would be exceeded
            while self._entries and (
                len(self._entries) >= self._max_items
                or self._current_total_bytes_locked() + len(content) > self._max_total_bytes
            ):
                oldest_token = next(iter(self._entries))
                del self._entries[oldest_token]

            self._entries[token] = entry

        return entry

    def get(self, token: str) -> StoredCleanedFile | None:
        """Retrieve a non-expired cleaned file entry, or None if missing/expired."""
        if not token or len(token) > 128:
            return None

        now = time.monotonic()
        with self._lock:
            self._purge_expired_locked(now)
            return self._entries.get(token)

    def clear(self) -> None:
        """Remove all stored entries."""
        with self._lock:
            self._entries.clear()


@lru_cache
def get_cleaned_file_store() -> CleanedFileStore:
    """Return shared ephemeral store configured from application settings."""
    settings: Settings = get_settings()
    return CleanedFileStore(
        ttl_seconds=settings.cleaned_download_ttl_seconds,
        max_items=settings.cleaned_store_max_items,
        max_total_bytes=settings.cleaned_store_max_bytes,
    )
