import random
import pytest

from PIL import Image, ImageDraw

from snapfloat.services.long_capture_service import ScrollStitcher
from snapfloat.services import long_capture_service


def page(seed=7):
    randomizer = random.Random(seed)
    image = Image.new("RGB", (240, 900), "white")
    draw = ImageDraw.Draw(image)
    for y in range(0, 900, 12):
        draw.rectangle((15, y, randomizer.randint(70, 220), y + 7),
                       fill=tuple(randomizer.randrange(180) for _ in range(3)))
    return image


def test_scroll_stitch_matches_original_pixels():
    original = page()
    stitcher = ScrollStitcher(original.crop((0, 0, 240, 400)))
    assert stitcher.append(original.crop((0, 123, 240, 523)))
    assert stitcher.append(original.crop((0, 266, 240, 666)))
    assert stitcher.result().size == (240, 666)
    assert stitcher.result().tobytes() == original.crop((0, 0, 240, 666)).tobytes()


def test_static_frame_is_not_duplicated_and_unrelated_is_rejected():
    first = page().crop((0, 0, 240, 400))
    stitcher = ScrollStitcher(first)
    assert stitcher.append(first)
    assert stitcher.height == 400
    assert not stitcher.append(page(100).crop((0, 0, 240, 400)))
    assert stitcher.result().tobytes() == first.tobytes()


def test_accidental_upward_scroll_returns_without_duplicate_pixels():
    original = page()
    first = original.crop((0, 0, 240, 400))
    next_frame = original.crop((0, 123, 240, 523))
    stitcher = ScrollStitcher(first)
    assert stitcher.append(next_frame)
    assert not stitcher.append(first)
    assert stitcher.height == 523
    assert stitcher.append(next_frame)
    assert stitcher.height == 523
    assert stitcher.append(original.crop((0, 266, 240, 666)))
    assert stitcher.result().tobytes() == original.crop((0, 0, 240, 666)).tobytes()


@pytest.mark.parametrize("height_limit,pixels,expected", [(550, 80000000, 550),
                                                        (60000, 240 * 530, 530)])
def test_limit_keeps_contiguous_pixels_without_overshoot(monkeypatch, height_limit, pixels, expected):
    monkeypatch.setattr(long_capture_service, "LONG_CAPTURE_MAX_HEIGHT", height_limit)
    monkeypatch.setattr(long_capture_service, "LONG_CAPTURE_MAX_PIXELS", pixels)
    original = page()
    stitcher = ScrollStitcher(original.crop((0, 0, 240, 400)))
    assert stitcher.append(original.crop((0, 123, 240, 523)))
    assert stitcher.append(original.crop((0, 266, 240, 666)))
    assert stitcher.height == stitcher.limit == expected
    assert stitcher.result().tobytes() == original.crop((0, 0, 240, expected)).tobytes()
