"""Tests for shared MusicBrainz alias normalization."""

from datetime import timezone

import pytest

from data_pipeline.musicbrainz.aliases import (
    normalize_alias_name,
    parse_optional_integer,
    parse_boolean,
    parse_timestamp,
    parse_partial_date,
    normalize_alias,
)


ALIAS_TYPES = {
    "1": "instrument_name",
    "2": "search_hint",
    "3": "brand_name",
}


def make_alias(**changes):
    row = [
        "100",
        "10",
        "Guitár",
        "es",
        "0",
        "2026-11-28 00:22:06+00",
        "1",
        "Guitár",
        r"\N",
        r"\N",
        r"\N",
        r"\N",
        r"\N",
        r"\N",
        "t",
        "f",
    ]

    fields = {
        "alias_id": 0,
        "entity_id": 1,
        "name": 2,
        "locale": 3,
        "timestamp": 5,
        "alias_type": 6,
        "sort_name": 7,
        "begin_year": 8,
        "begin_month": 9,
        "begin_day": 10,
        "end_year": 11,
        "end_month": 12,
        "end_day": 13,
        "primary": 14,
        "ended": 15,
    }

    for key, value in changes.items():
        row[fields[key]] = value

    return row


@pytest.mark.parametrize(
    "name,expected",
    [
        ("GUITAR", "guitar"),
        ("  Guitar  ", "guitar"),
        ("Ｇｕｉｔａｒ", "guitar"),
        ("Guitár", "guitár"),
        ("대금", "대금"),
        ("馬頭琴", "馬頭琴"),
        ("Straße", "strasse"),
        ("Ge\u0301nde\u0300r", "géndèr"),
    ],
)
def test_normalize_alias_name(name, expected):
    assert normalize_alias_name(name) == expected


@pytest.mark.parametrize("name", ["", "   ", None, 123])
def test_invalid_alias_name(name):
    with pytest.raises(ValueError):
        normalize_alias_name(name)


@pytest.mark.parametrize(
    "value,expected",
    [
        (r"\N", None),
        ("1900", 1900),
        ("12", 12),
        ("-100", -100),
    ],
)
def test_parse_optional_integer(value, expected):
    assert parse_optional_integer(value) == expected


@pytest.mark.parametrize(
    "value,expected",
    [("t", True), ("f", False)],
)
def test_parse_boolean(value, expected):
    assert parse_boolean(value) is expected


@pytest.mark.parametrize(
    "value",
    ["true", "false", "1", "", r"\N"],
)
def test_invalid_boolean(value):
    with pytest.raises(ValueError):
        parse_boolean(value)


def test_parse_timestamp():
    value = parse_timestamp(
        "2026-11-28 00:22:06+00"
    )

    assert value.year == 2026
    assert value.month == 11
    assert value.tzinfo == timezone.utc


def test_missing_timestamp():
    assert parse_timestamp(r"\N") is None


def test_timezone_required():
    with pytest.raises(ValueError, match="timezone"):
        parse_timestamp("2026-11-28 00:22:06")


@pytest.mark.parametrize(
    "parts,expected",
    [
        ((r"\N", r"\N", r"\N"), (None, None, None)),
        (("1900", r"\N", r"\N"), (1900, None, None)),
        (("1900", "5", r"\N"), (1900, 5, None)),
        (("1900", "5", "12"), (1900, 5, 12)),
    ],
)
def test_partial_dates(parts, expected):
    assert parse_partial_date(*parts) == expected


@pytest.mark.parametrize(
    "parts",
    [
        ("1900", "0", "1"),
        ("1900", "13", "1"),
        ("1900", "1", "0"),
        ("1900", "1", "32"),
    ],
)
def test_invalid_partial_dates(parts):
    with pytest.raises(ValueError):
        parse_partial_date(*parts)


def test_normalize_complete_alias():
    row = normalize_alias(make_alias(), ALIAS_TYPES)

    assert row["source_alias_id"] == 100
    assert row["source_entity_id"] == 10
    assert row["name"] == "Guitár"
    assert row["normalized_name"] == "guitár"
    assert row["sort_name"] == "Guitár"
    assert row["locale"] == "es"
    assert row["alias_type"] == "instrument_name"
    assert row["primary_for_locale"] is True
    assert row["ended"] is False


@pytest.mark.parametrize(
    "source_type,expected",
    [
        ("1", "instrument_name"),
        ("2", "search_hint"),
        ("3", "brand_name"),
        (r"\N", None),
    ],
)
def test_alias_classification(source_type, expected):
    row = normalize_alias(
        make_alias(alias_type=source_type),
        ALIAS_TYPES,
    )

    assert row["alias_type"] == expected


def test_missing_locale():
    row = normalize_alias(
        make_alias(locale=r"\N"),
        ALIAS_TYPES,
    )

    assert row["locale"] is None


def test_historical_alias():
    row = normalize_alias(
        make_alias(
            begin_year="1850",
            end_year="1900",
            ended="t",
        ),
        ALIAS_TYPES,
    )

    assert row["begin_date_year"] == 1850
    assert row["end_date_year"] == 1900
    assert row["end_date_month"] is None
    assert row["ended"] is True


def test_ended_without_exact_date():
    row = normalize_alias(
        make_alias(ended="t"),
        ALIAS_TYPES,
    )

    assert row["ended"] is True
    assert row["end_date_year"] is None


def test_end_date_requires_ended_status():
    with pytest.raises(ValueError, match="ended"):
        normalize_alias(
            make_alias(end_year="1900"),
            ALIAS_TYPES,
        )


def test_unknown_alias_type():
    with pytest.raises(ValueError, match="Unknown alias type"):
        normalize_alias(
            make_alias(alias_type="999"),
            ALIAS_TYPES,
        )


def test_empty_sort_name():
    with pytest.raises(ValueError, match="sort name"):
        normalize_alias(
            make_alias(sort_name=""),
            ALIAS_TYPES,
        )


def test_invalid_column_count():
    with pytest.raises(ValueError, match="column count"):
        normalize_alias(
            make_alias()[:-1],
            ALIAS_TYPES,
        )