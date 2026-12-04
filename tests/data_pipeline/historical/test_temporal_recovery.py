"""Tests for conservative temporal uncertainty recovery."""

import pytest

from data_pipeline.historical.temporal_recovery import (
    recover_uncertain_releases,
)


def fact(property_name, start, end=None):
    return {
        "property_name": property_name,
        "start_year": start,
        "end_year": start if end is None else end,
    }


def profile(years, births=(1913, 1915), deaths=(1983,)):
    return {
        "artist_id": 1,
        "activity_boundaries": [
            fact("work_period_start", 1941),
            fact("work_period_end", 1982),
        ],
        "lifespan_boundaries": [
            *[fact("birth_date", year) for year in births],
            *[fact("death_date", year) for year in deaths],
        ],
        "album_chronology": [
            {
                "album_id": index + 1,
                "release_year": year,
            }
            for index, year in enumerate(years)
        ],
    }


def test_conflicting_birth_years_recovered():
    results = recover_uncertain_releases(
        profile([1957])
    )

    assert len(results) == 1
    assert results[0]["activity_status"] == "plausible_release"
    assert results[0]["evaluated_boundary_combinations"] == 2


@pytest.mark.parametrize("year", [1941, 1957, 1982])
def test_compatible_career_years(year):
    assert len(recover_uncertain_releases(
        profile([year])
    )) == 1


@pytest.mark.parametrize("year", [1900, 1914, 1940, 1983, 1990])
def test_invalid_release_years_not_recovered(year):
    assert recover_uncertain_releases(
        profile([year])
    ) == []


def test_no_conflict_requires_no_recovery():
    assert recover_uncertain_releases(
        profile([1957], births=(1913,))
    ) == []


def test_conflicting_death_dates():
    p = profile(
        [1957, 1980, 1981],
        deaths=(1980, 1983),
    )

    # Isolate death-date uncertainty from career-end
    # contradictions.
    p["activity_boundaries"] = [
        fact("work_period_start", 1941),
    ]

    results = recover_uncertain_releases(p)

    assert [r["release_year"] for r in results] == [
        1957, 1980
    ]


def test_contradictory_death_and_career_alternative():
    p = profile(
        [1957, 1981],
        deaths=(1980, 1983),
    )

    # The documented career ends in 1982, which
    # contradicts the possible death year of 1980.
    assert recover_uncertain_releases(p) == []


def test_multiple_boundary_alternatives():
    results = recover_uncertain_releases(
        profile(
            [1957],
            deaths=(1983, 1985),
        )
    )

    assert results[0]["evaluated_boundary_combinations"] == 4


def test_one_incompatible_alternative_prevents_recovery():
    assert recover_uncertain_releases(
        profile([1957], births=(1913, 1960))
    ) == []


def test_original_chronology_preserved():
    p = profile([1957])

    results = recover_uncertain_releases(p)

    assert p["album_chronology"] == [
        {"album_id": 1, "release_year": 1957}
    ]

    assert results[0]["original_activity_status"] == (
        "uncertain_boundaries"
    )


def test_uncertainty_not_claimed_resolved():
    result = recover_uncertain_releases(
        profile([1957])
    )[0]

    assert not result["boundary_conflicts_resolved"]

    assert {
        option["interval"]
        for option in result["boundary_alternatives"]["birth"]
    } == {
        (1913, 1913),
        (1915, 1915),
    }


def test_imprecise_boundary_retains_uncertainty():
    p = profile([1957])

    p["activity_boundaries"].append(
        fact("work_period_start", 1950, 1960)
    )

    assert recover_uncertain_releases(p) == []


def test_excessive_scenario_count_fails_closed(monkeypatch):
    monkeypatch.setattr(
        "data_pipeline.historical.temporal_recovery."
        "MAX_BOUNDARY_COMBINATIONS",
        1,
    )

    assert recover_uncertain_releases(
        profile([1957])
    ) == []


def test_activity_recovery_disabled_by_default():
    from data_pipeline.historical.activity import (
        infer_artist_activity,
    )

    result = infer_artist_activity(profile([1957]))

    assert result["plausible_release_years"] == []


def test_activity_recovery_enabled():
    from data_pipeline.historical.activity import (
        infer_artist_activity,
    )

    result = infer_artist_activity(
        profile([1957, 1990]),
        recover_conflicts=True,
    )

    assert result["plausible_release_years"] == [1957]
    assert result["excluded_release_years"] == [1990]
    assert result["recovered_release_count"] == 1


def test_integrated_recovery_preserves_provenance():
    from data_pipeline.historical.activity import (
        infer_artist_activity,
    )

    result = infer_artist_activity(
        profile([1957]),
        recover_conflicts=True,
    )

    release = result["classified_releases"][0]

    assert release["original_activity_status"] == (
        "uncertain_boundaries"
    )

    assert release["recovery_method"] == (
        "universal_boundary_compatibility"
    )

    assert result["boundaries"]["birth"]["status"] == (
        "conflicting"
    )


def test_catalog_matching_with_temporal_recovery():
    from data_pipeline.historical.catalog_context import (
        index_country_scopes,
        match_catalog_album_contexts,
    )

    scopes = index_country_scopes([{
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Test context",
        "scope_id": 1,
        "scope_type": "affected_region",
        "geographical_wikidata_id": "Q258",
        "start_year": 1948,
        "end_year": 1994,
    }])

    p = profile([1957, 1990])

    assert match_catalog_album_contexts(
        p, "ZA", scopes
    ) == []

    results = match_catalog_album_contexts(
        p,
        "ZA",
        scopes,
        recover_temporal_conflicts=True,
    )

    assert len(results) == 1
    assert results[0]["release_year"] == 1957

    assert results[0]["chronology_evidence"][
        "recovery_method"
    ] == "universal_boundary_compatibility"


def test_album_context_matching_with_temporal_recovery():
    from data_pipeline.historical.album_context import (
        match_album_contexts,
    )

    historical_matches = [{
        "artist_id": 1,
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Test context",
        "scope_id": 1,
        "matched_year": 1957,
        "evidence_level": "contextual",
        "scope_evidence": {
            "start_year": 1948,
            "end_year": 1994,
        },
    }]

    p = profile([1957, 1990])

    assert match_album_contexts(
        p, historical_matches
    ) == []

    results = match_album_contexts(
        p,
        historical_matches,
        recover_temporal_conflicts=True,
    )

    assert len(results) == 1
    assert results[0]["release_year"] == 1957

    assert results[0]["chronology_evidence"][
        "original_activity_status"
    ] == "uncertain_boundaries"
