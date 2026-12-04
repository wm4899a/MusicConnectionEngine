import pytest

from datetime import date

from app.posthumous_releases import (
    date_bounds,
    compare_release_to_death,
)


@pytest.mark.parametrize("release, death, expected", [
    ("2000", "1999", "after_death"),
    ("1999", "1999", "uncertain"),
    ("1999-05", "1999-06", "before_death"),
    ("1999-06", "1999-06", "uncertain"),
    ("1999-06-11", "1999-06-10", "after_death"),
    ("1999-06-10", "1999-06-10", "uncertain"),
    ("1999-06-09", "1999-06-10", "before_death"),
    ("1999-12-31", "1999", "uncertain"),
    ("2000-01-01", "1999", "after_death"),
    (None, "1999", "unknown"),
    ("2000", None, "unknown"),
    ("2000-13", "1999", "unknown"),
    ("2001-02-29", "1999", "unknown"),
    ("invalid", "1999", "unknown"),
])
def test_temporal_comparison(release, death, expected):
    assert compare_release_to_death(release, death) == expected


def test_leap_year_bounds():
    assert date_bounds("2000-02") == (
        date(2000, 2, 1),
        date(2000, 2, 29),
    )


def test_year_bounds():
    assert date_bounds("1999") == (
        date(1999, 1, 1),
        date(1999, 12, 31),
    )


from app.posthumous_releases import classify_artist_release


@pytest.mark.parametrize("kind, lifespan, expected", [
    ("Person", {"ended": True, "end": "1999"}, "after_death"),
    ("Person", {"ended": False, "end": None}, "unknown"),
    ("Group", {"ended": True, "end": "1999"}, "not_applicable"),
    ("Person", None, "unknown"),
    ("Person", {"ended": True, "end": "2001"}, "before_death"),
    ("Person", {"ended": True, "end": "2000"}, "uncertain"),
    ("Person", {"ended": True, "end": None}, "unknown"),
    ("Person", {"ended": "true", "end": "1999"}, "unknown"),
])
def test_artist_release_classification(kind, lifespan, expected):
    assert classify_artist_release(
        "2000", kind, lifespan
    ) == expected
