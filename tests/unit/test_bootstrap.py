from snapfloat import __version__
from snapfloat.config import MAX_HISTORY_ITEMS, THUMBNAIL_WIDTH


def test_bootstrap_metadata_and_configuration() -> None:
    assert __version__ == "0.1.0"
    assert MAX_HISTORY_ITEMS == 200
    assert THUMBNAIL_WIDTH == 80
