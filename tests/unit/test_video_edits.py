from pathlib import Path

import pytest

from snapfloat.services.video_edits import Edit, render_arguments


def graph(edits, audio=True):
    args = render_arguments(Path("in.mp4"), Path("out.mp4"), 4, edits, audio)
    return args[args.index("-filter_complex") + 1]


def test_overlapping_delete_speed_and_mute():
    result = graph([Edit("delete", 1, 2), Edit("speed", 2, 4, 4), Edit("mute", 3, 4)])
    assert "trim=start=1:end=2" not in result
    assert "atempo=4,volume=0" in result
    assert "concat=n=3:v=1:a=1" in result


def test_mask_uses_source_coordinates_before_global_crop():
    result = graph([Edit("crop", 0, 4, box=(4, 6, 120, 80)),
                    Edit("mask", 1, 3, box=(12, 20, 40, 40))], False)
    assert result.index("overlay=12:20") < result.index("crop=120:80")
    assert "gte(t,1)*lt(t,3)" in result
    assert "atrim" not in result


def test_delete_everything_is_recoverable():
    with pytest.raises(ValueError):
        graph([Edit("delete", 0, 4)])
