from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from PIL import Image

from snapfloat.storage.storage_service import StorageService


def test_persists_png_and_metadata_across_restart(tmp_path: Path) -> None:
    service = StorageService(tmp_path)
    saved = service.add_image(Image.new("RGB", (12, 7), "red"))
    assert saved.file_path.is_file()
    assert saved.width == 12 and saved.height == 7
    assert saved.file_size == saved.file_path.stat().st_size
    assert saved.created_at.tzinfo == timezone.utc
    service.close()

    with StorageService(tmp_path) as reopened:
        loaded = reopened.get(saved.id)
        assert loaded == saved
        assert reopened.check_consistency() == []


def test_delete_removes_record_and_file(tmp_path: Path) -> None:
    with StorageService(tmp_path) as service:
        saved = service.add_image(Image.new("RGBA", (3, 4)))
        assert service.delete(saved.id)
        assert service.get(saved.id) is None
        assert not saved.file_path.exists()
        assert not service.delete(saved.id)


def test_retention_removes_oldest_image(tmp_path: Path) -> None:
    with StorageService(tmp_path, max_items=2) as service:
        records = [service.add_image(Image.new("RGB", (i + 1, 2))) for i in range(3)]
        remaining = service.list_images()
        assert len(remaining) == 2
        assert records[0].id not in {record.id for record in remaining}
        assert not records[0].file_path.exists()


def test_consistency_reports_missing_files(tmp_path: Path) -> None:
    with StorageService(tmp_path) as service:
        saved = service.add_image(Image.new("RGB", (2, 2)))
        saved.file_path.unlink()
        assert service.check_consistency() == [saved.id]
