from storage_steward.utils import human_size, parse_size
from storage_steward.categories import category_for, CATEGORIES


def test_parse_size():
    assert parse_size("100M") == 100 * 1024**2
    assert parse_size("1G") == 1024**3
    assert parse_size("500MB") == 500 * 1024**2


def test_human_size():
    assert "MB" in human_size(1024**2)


def test_category_for():
    from pathlib import Path
    assert category_for(Path("photo.jpg")) == "Images"
    assert category_for(Path("script.py")) == "Code"
    assert category_for(Path("unknown.xyz")) == "Other"
    assert "pdf" in CATEGORIES
