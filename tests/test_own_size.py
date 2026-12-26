"""Свой размер кадра в Cut."""
from lovi.editor.model import FORMATS, Project, own_key, own_size


def test_key_is_clamped_and_even():
    assert own_key(1921, 541) == "1920x540"
    assert own_key(1, 99999) == "64x7680"


def test_bad_keys():
    for key in ("0x0", "1921x540", "ax5", "1920", "led"):
        assert own_size(key) is None


def test_project_keeps_own_size():
    made = Project.from_json(Project("1536x384").to_json())
    assert made.size == (1536, 384) and "1536x384" in FORMATS and "5x5" not in FORMATS
