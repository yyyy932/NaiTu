import pytest

from snapfloat.services.ocr_text import prepare_text


def word(text, x, width, y=50, height=23):
    return dict(text=text, x=x, y=y, width=width, height=height)


@pytest.mark.parametrize("component,expected", [("尔", "你"), ("也", "他"), ("门", "们"),
    ("主", "住"), ("乍", "作"), ("故", "做"), ("牛", "件"), ("本", "体")])
def test_radicals_only_merge_in_one_glyph_box(component, expected):
    payload = dict(lines=[dict(text=f"亻 {component}",
                              words=[word("亻", 238, 8), word(component, 245, 17)])])
    assert prepare_text(payload) == (expected, 1)


@pytest.mark.parametrize("right", [word("主", 263, 23), word("主", 245, 17, y=80),
                                  word("主", 260, 17), word("主", 245, 30)])
def test_separate_characters_must_not_merge(right):
    assert prepare_text(dict(lines=[dict(text="亻 主", words=[word("亻", 238, 8), right])])) == ("亻主", 0)


def test_arbitrary_chinese_english_and_punctuation_are_not_guessed():
    assert prepare_text(dict(text="你 好\nHello World 123 + 亻主")) == ("你好\nHello World 123 + 亻主", 0)
    assert prepare_text(dict(lines=[dict(text="亻 + 主", words=[word("亻",0,8),word("+",9,8),word("主",18,17)])]))[1] == 0
