"""Tests for historical release-market evidence."""

import pytest

from data_pipeline.historical.catalog_context import (
    index_country_scopes,
)

from data_pipeline.historical.release_market_context import (
    match_release_market_contexts,
)


def scope(**overrides):
    return {
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Example historical context",
        "scope_id": 1,
        "scope_type": "affected_region",
        "geographical_wikidata_id": "Q155",
        "start_year": 1964,
        "end_year": 1985,
        **overrides,
    }


def release(**overrides):
    return {
        "release_id": 100,
        "album_id": 200,
        "country": "BR",
        "release_date_raw": "1970",
        "status": "Official",
        **overrides,
    }


def match(records):
    return match_release_market_contexts(
        records,
        index_country_scopes([scope()]),
    )


def test_valid_release_market_match():
    results = match([release()])

    assert len(results) == 1

    result = results[0]

    assert result["album_id"] == 200
    assert result["release_id"] == 100
    assert result["release_year"] == 1970
    assert result["release_country"] == "BR"
    assert result["evidence_type"] == "release_market_overlap"


@pytest.mark.parametrize("year", ["1964", "1985"])
def test_inclusive_scope_boundaries(year):
    assert len(match([
        release(release_date_raw=year)
    ])) == 1


@pytest.mark.parametrize("year", ["1963", "1986"])
def test_outside_historical_period(year):
    assert match([
        release(release_date_raw=year)
    ]) == []


@pytest.mark.parametrize("country", [
    "XW",
    "XE",
    "US",
    None,
    "",
])
def test_unmatched_or_ambiguous_geography(country):
    assert match([
        release(country=country)
    ]) == []


@pytest.mark.parametrize("status", [
    "Bootleg",
    "Promotion",
    None,
])
def test_nonofficial_release_excluded(status):
    assert match([
        release(status=status)
    ]) == []


@pytest.mark.parametrize("date", [None, ""])
def test_missing_chronology_excluded(date):
    assert match([
        release(release_date_raw=date)
    ]) == []


def test_duplicate_release_evidence():
    record = release()

    assert len(match([record] * 50)) == 1


def test_distinct_editions_preserved():
    results = match([
        release(release_id=100),
        release(release_id=101),
    ])

    assert len(results) == 2

    assert {
        row["release_id"] for row in results
    } == {100, 101}


def test_no_unsupported_historical_claims():
    result = match([release()])[0]

    assert result["release_market_metadata_supported"]

    assert not result["original_release_established"]
    assert not result["historical_presence_established"]
    assert not result["artist_activity_established"]
    assert not result["recording_location_established"]
    assert not result["participation_established"]
    assert not result["causal_influence_established"]

    assert "artist_id" not in result

    assert result["release_evidence"] == release()
    assert result["scope_evidence"] == scope()


def test_normalized_country_and_status():
    assert len(match([
        release(
            country=" br ",
            status=" official ",
        )
    ])) == 1
