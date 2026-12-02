"""SQLite-backed screenshot metadata and PNG file storage."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
import sqlite3
from uuid import UUID, uuid4

from PIL import Image

from snapfloat.config import MAX_HISTORY_ITEMS, get_data_directory
from snapfloat.domain.screenshot import Screenshot

logger = logging.getLogger(__name__)


class StorageError(RuntimeError):
    """Raised when screenshot persistence cannot be completed."""


class StorageService:
    """Persist PNG images and their metadata in a user data directory."""

    def __init__(self, data_directory: Path | None = None, max_items: int = MAX_HISTORY_ITEMS,
                 image_directory: Path | None = None) -> None:
        if max_items < 1:
            raise ValueError("max_items must be positive")
        self.data_directory = Path(data_directory) if data_directory else get_data_directory()
        self.image_directory = Path(image_directory) if image_directory else self.data_directory / "images"
        self.database_path = self.data_directory / "snapfloat.sqlite3"
        self.max_items = max_items
        self.data_directory.mkdir(parents=True, exist_ok=True)
        self.image_directory.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.database_path)
        self._connection.row_factory = sqlite3.Row
        self._initialize_schema()

    def set_image_directory(self, directory: Path) -> None:
        """Set the directory used for future screenshots without moving history."""
        target = Path(directory).expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)
        self.image_directory = target

    def _initialize_schema(self) -> None:
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS screenshots (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                width INTEGER NOT NULL CHECK(width > 0),
                height INTEGER NOT NULL CHECK(height > 0),
                file_path TEXT NOT NULL UNIQUE,
                file_size INTEGER NOT NULL CHECK(file_size >= 0)
            )"""
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_screenshots_created_at "
            "ON screenshots(created_at DESC)"
        )
        self._connection.commit()

    def add_image(self, image: Image.Image, preserve_id: UUID | None = None) -> Screenshot:
        """Save an image as PNG, register it, and enforce the retention limit."""
        image_id = uuid4()
        path = self.image_directory / f"{image_id}.png"
        temp_path = self.image_directory / f".{image_id}.tmp"
        created_at = datetime.now(timezone.utc)
        try:
            image.convert("RGBA").save(temp_path, format="PNG")
            temp_path.replace(path)
            size = path.stat().st_size
            record = Screenshot(image_id, created_at, image.width, image.height, path, size)
            with self._connection:
                self._connection.execute(
                    "INSERT INTO screenshots VALUES (?, ?, ?, ?, ?, ?)",
                    (str(record.id), record.created_at.isoformat(), record.width,
                     record.height, str(record.file_path), record.file_size),
                )
                self._prune_old_records(preserve_id)
            return record
        except Exception as exc:
            temp_path.unlink(missing_ok=True)
            # If the database transaction failed, do not leave an untracked PNG.
            if path.exists() and self.get(image_id) is None:
                path.unlink(missing_ok=True)
            logger.exception("Could not save screenshot")
            raise StorageError(f"Could not save screenshot: {exc}") from exc

    def _prune_old_records(self, preserve_id: UUID | None = None) -> None:
        # An edited copy must not prune its source. With a limit of one, retain both.
        offset = max(1, self.max_items - 1) if preserve_id and self.get(preserve_id) else self.max_items
        rows = self._connection.execute(
            "SELECT id, file_path FROM screenshots WHERE id != ? ORDER BY created_at DESC, id DESC "
            "LIMIT -1 OFFSET ?", (str(preserve_id) if preserve_id else "", offset),
        ).fetchall()
        for row in rows:
            self._connection.execute("DELETE FROM screenshots WHERE id = ?", (row["id"],))
            Path(row["file_path"]).unlink(missing_ok=True)

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Screenshot:
        return Screenshot(UUID(row["id"]), datetime.fromisoformat(row["created_at"]),
                          row["width"], row["height"], Path(row["file_path"]), row["file_size"])

    def list_images(self, search: str = "") -> list[Screenshot]:
        """Return newest records first, optionally filtering by UUID or filename."""
        query = ("SELECT * FROM screenshots WHERE id LIKE ? OR file_path LIKE ? "
                 "ORDER BY created_at DESC, id DESC")
        pattern = f"%{search}%"
        rows = self._connection.execute(query, (pattern, pattern)).fetchall()
        return [self._from_row(row) for row in rows]

    def get(self, image_id: UUID) -> Screenshot | None:
        """Return one record by UUID, or None when absent."""
        row = self._connection.execute(
            "SELECT * FROM screenshots WHERE id = ?", (str(image_id),)
        ).fetchone()
        return self._from_row(row) if row else None

    def delete(self, image_id: UUID) -> bool:
        """Delete metadata and its image; report whether a record existed."""
        record = self.get(image_id)
        if record is None:
            return False
        with self._connection:
            self._connection.execute("DELETE FROM screenshots WHERE id = ?", (str(image_id),))
        try:
            record.file_path.unlink(missing_ok=True)
        except OSError as exc:
            logger.exception("Could not delete screenshot file %s", record.file_path)
            raise StorageError(f"Record deleted but image file could not be removed: {exc}") from exc
        return True

    def check_consistency(self) -> list[UUID]:
        """Return IDs whose files are missing or whose recorded sizes differ."""
        invalid: list[UUID] = []
        for record in self.list_images():
            try:
                valid = record.file_path.is_file() and record.file_path.stat().st_size == record.file_size
            except OSError:
                valid = False
            if not valid:
                invalid.append(record.id)
        return invalid

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._connection.close()

    def __enter__(self) -> StorageService:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
