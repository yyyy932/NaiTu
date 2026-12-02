"""Domain model for a locally stored screenshot."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Screenshot:
    """Metadata describing a persisted PNG screenshot."""

    id: UUID
    created_at: datetime
    width: int
    height: int
    file_path: Path
    file_size: int
