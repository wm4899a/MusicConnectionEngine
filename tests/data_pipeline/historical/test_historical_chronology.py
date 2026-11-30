from datetime import date

import pytest

from data_pipeline.historical.chronology import (
    extract_release_year,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1965", 1965),
        ("1965-07", 1965),
        ("1965-07-21", 1965),
        ("2000-02-29", 2000),
        (" 1970 ", 1970),
        ("2026", 2026),
        ("0001", 1),
    ],
)
def test_valid_raw_release_dates(raw, expected):

    assert extract_release_year(
        release_date_raw=raw,
        max_year=2026,
    ) == expected


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "unknown",
        "196",
        "19650",
        "0000",
        "2027",
        "1965-00",
        "1965-13",
        "1965-02-30",
        "1900-02-29",
        "1965-04-31",
        "1965-01-00",
        "1965-1",
        "1965-01-1",
        "1965-01-01-extra",
        "1965/01/01",
        "1965–1967",
        "-0044",
        1965,
        [],
        {},
    ],
)
def test_invalid_raw_release_dates(raw):

    assert extract_release_year(
        release_date_raw=raw,
        max_year=2026,
    ) is None


def test_full_release_date():

    assert extract_release_year(
        release_date=date(1975, 6, 15),
        max_year=2026,
    ) == 1975


def test_full_date_takes_precedence():

    assert extract_release_year(
        release_date=date(1975, 6, 15),
        release_date_raw="1974",
        max_year=2026,
    ) == 1975


def test_raw_date_fallback():

    assert extract_release_year(
        release_date=None,
        release_date_raw="1974",
        max_year=2026,
    ) == 1974


def test_future_full_date_rejected():

    assert extract_release_year(
        release_date=date(2027, 1, 1),
        max_year=2026,
    ) is None


def test_future_full_date_not_overridden():

    assert extract_release_year(
        release_date=date(2027, 1, 1),
        release_date_raw="1975",
        max_year=2026,
    ) is None


def test_missing_dates():

    assert extract_release_year(
        max_year=2026,
    ) is None


def test_configurable_year_boundary():

    assert extract_release_year(
        release_date_raw="1980",
        max_year=1979,
    ) is None


def test_inclusive_year_boundary():

    assert extract_release_year(
        release_date_raw="1980",
        max_year=1980,
    ) == 1980