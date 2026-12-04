"""Tests for catalog-based historical context matching."""

from unittest.mock import patch

import pytest

from data_pipeline.historical.catalog_context import (
    index_country_scopes,
    match_catalog_album_contexts,
)


def scope(**overrides):
    return {
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Test historical context",
        "scope_id": 1,
        "scope_type": "affected_region",
        "geographical_wikidata_id": "Q155",
        "start_year": 1964,
        "end_year": 1985,
        **overrides,
    }


def profile():
    return {"artist_id": 1}


def release(year=1970, status="plausible_release"):
    return {
        "album_id": 100,
        "release_year": year,
        "activity_status": status,
    }


def match(releases, country="BR", conflicts=()):
    with patch(
        "data_pipeline.historical.catalog_context.infer_artist_activity",
        return_value={
            "classified_releases": releases,
            "boundary_conflicts": list(conflicts),
        },
    ):
        return match_catalog_album_contexts(
            profile(),
            country,
            index_country_scopes([scope()]),
        )


def test_country_scope_index():
    assert index_country_scopes([scope()]) == {
        "BR": [scope()]
    }


def test_subnational_scope_excluded():
    assert index_country_scopes([
        scope(geographical_wikidata_id="Q1494")
    ]) == {}


@pytest.mark.parametrize("kind", [
    "musical_movement",
    "cultural_movement",
    "social_movement",
])
def test_movement_not_inferred(kind):
    assert index_country_scopes([
        scope(context_type=kind)
    ]) == {}


def test_nonregional_scope_excluded():
    assert index_country_scopes([
        scope(scope_type="event_location")
    ]) == {}


@pytest.mark.parametrize("overrides", [
    {"start_year": None},
    {"end_year": None},
    {"start_year": 1990},
])
def test_invalid_scope_dates(overrides):
    assert index_country_scopes([
        scope(**overrides)
    ]) == {}


def test_valid_album_match():
    results = match([release()])

    assert len(results) == 1
    assert results[0]["album_id"] == 100
    assert results[0]["release_year"] == 1970


@pytest.mark.parametrize("year", [1964, 1985])
def test_inclusive_scope_boundaries(year):
    assert len(match([release(year)])) == 1


@pytest.mark.parametrize("year", [1963, 1986])
def test_outside_historical_period(year):
    assert match([release(year)]) == []


@pytest.mark.parametrize("status", [
    "posthumous",
    "uncertain_boundaries",
    "after_documented_career",
    "before_documented_career",
    "inconsistent_boundaries",
])
def test_invalid_activity_excluded(status):
    assert match([release(status=status)]) == []


def test_wrong_country():
    assert match([release()], country="AR") == []


def test_missing_country():
    assert match([release()], country=None) == []


def test_normalized_country_code():
    assert len(match([release()], country=" br ")) == 1


def test_contradictory_boundaries():
    assert match(
        [release()],
        conflicts=["reversed_lifespan"],
    ) == []


def test_duplicate_album_evidence():
    assert len(match([release(), release()])) == 1


def test_album_specific_not_entire_discography():
    releases = [
        release(1970),
        {
            **release(1990),
            "album_id": 101,
        },
    ]

    results = match(releases)

    assert [r["album_id"] for r in results] == [100]


def test_no_unsupported_historical_claims():
    result = match([release()])[0]

    assert not result["historical_presence_established"]
    assert not result["participation_established"]
    assert not result["recording_location_established"]
    assert not result["release_market_established"]
    assert not result["causal_influence_established"]


def test_provenance_preserved():
    result = match([release()])[0]

    assert result["scope_evidence"] == scope()
    assert result["chronology_evidence"] == release()
    assert result["geographical_source"] == "artists.country"
