import pytest

from app.archive_context import (
    release_year,
    album_archive,
    artist_archive,
)


@pytest.mark.parametrize("value, expected", [
    ("1975", 1975),
    ("1975-09", 1975),
    ("1975-09-01", 1975),
    ("", None),
    (None, None),
    ("unknown", None),
    ("0000", None),
    ("9999", None),
])
def test_release_year(value, expected):
    assert release_year(value) == expected


def test_album_partial_release_date():
    result = album_archive(
        {"release_date_raw": "1975"},
        None, [], [], 0, None, None
    )

    assert "1975" in result["introduction"]

    assert any(
        item["kind"] == "year" and item["id"] == 1975
        for item in result["threads"]
    )


def test_missing_album_evidence():
    result = album_archive(
        {}, None, [], [], 0, None, None
    )

    metrics = {
        item["label"]: item["value"]
        for item in result["metrics"]
    }

    assert metrics["BPM coverage"] == "Unavailable"
    assert metrics["Track listing"] == "Unavailable"
    assert not result["article_available"]
    assert not result["threads"]


def test_album_audio_coverage():
    result = album_archive(
        {},
        {"bpm_recordings": 6, "total_recordings": 8},
        [], [], 8, 10, None
    )

    metrics = {
        item["label"]: item["value"]
        for item in result["metrics"]
    }

    assert metrics["BPM coverage"] == "75%"
    assert metrics["Track listing"] == 8


def test_zero_audio_coverage_is_not_missing():
    result = album_archive(
        {},
        {"bpm_recordings": 0, "total_recordings": 8},
        [], [], 0, 10, None
    )

    metrics = {
        item["label"]: item["value"]
        for item in result["metrics"]
    }

    assert metrics["BPM coverage"] == "0%"


def test_album_personnel_truncation():
    result = album_archive(
        {}, None, [],
        [{"artist_id": i} for i in range(101)],
        0, None, None
    )

    metrics = {
        item["label"]: item["value"]
        for item in result["metrics"]
    }

    assert metrics["Personnel"] == "100+"


def test_artist_catalog_deduplication():
    profile = {
        "albums": [
            {"album_id": 1, "release_date": "1975-01-01"},
            {"album_id": 1, "release_date": "1975-01-01"},
            {"album_id": 2, "release_date": "1980-01-01"},
            {"album_id": 3, "release_date": None},
        ]
    }

    result = artist_archive(profile, {})

    metrics = {
        item["label"]: item["value"]
        for item in result["metrics"]
    }

    assert metrics["Linked records"] == 3
    assert metrics["Dated records"] == 2
    assert metrics["Catalog period"] == "1975–1980"


def test_artist_without_biography():
    result = artist_archive({"albums": []}, {})

    assert not result["article_available"]
    assert "No linked records" in result["introduction"]


def test_artist_contextual_threads():
    result = artist_archive({}, {
        "genres": [{"genre_id": 12, "name": "Jazz"}],
        "locations": [
            {"area_id": 10, "name": "Chicago"},
            {"area_id": 10, "name": "Chicago"},
        ],
        "summary": {"article_extract": "Verified introduction"}
    })

    assert result["article_available"]
    assert len(result["threads"]) == 2
    assert result["threads"][0]["kind"] == "genre"
    assert result["threads"][1]["kind"] == "area"
