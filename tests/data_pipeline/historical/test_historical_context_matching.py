import pytest

from data_pipeline.historical.context_matching import (
    resolve_location_interval,
    match_location_to_scope,
    match_artist_contexts,
)

from data_pipeline.historical.context_repository import (
    index_context_scopes,
    evaluate_temporal_overlap,
)


def make_qualifier(property_id, year, precision=9):
    return {
        "snaktype": "value",
        "property": property_id,
        "datatype": "time",
        "datavalue": {
            "type": "time",
            "value": {
                "time": f"+{year:04d}-01-01T00:00:00Z",
                "precision": precision,
                "before": 0,
                "after": 0,
                "timezone": 0,
                "calendarmodel": (
                    "http://www.wikidata.org/entity/Q1985727"
                ),
            },
        },
    }


def make_location(**overrides):
    location = {
        "entity_id": 100,
        "property_name": "work_location",
        "qualifiers": {},
        "wikidata_statement_id": "Q123$location",
        "source_name": "Wikidata",
        "source_url": "https://www.wikidata.org/wiki/Q123",
        "source_references": [],
    }

    location.update(overrides)

    return location


def make_scope(**overrides):
    scope = {
        "scope_id": 1,
        "context_entity_id": 200,
        "context_type": "cultural_movement",
        "context_label": "Example movement",
        "geographical_entity_id": 100,
        "geographical_label": "Example city",
        "scope_type": "cultural_center",
        "start_year": 1950,
        "end_year": 1970,
        "scope_source_name": "Historical source",
        "scope_source_url": "https://example.org/history",
    }

    scope.update(overrides)

    return scope


def make_boundary(property_name, year):
    return {
        "property_name": property_name,
        "start_year": year,
        "end_year": year,
    }


def make_profile(**overrides):
    profile = {
        "artist_id": 1,
        "locations": [make_location()],
        "activity_boundaries": [
            make_boundary("work_period_start", 1945),
            make_boundary("work_period_end", 1980),
        ],
        "lifespan_boundaries": [
            make_boundary("birth_date", 1920),
            make_boundary("death_date", 1990),
        ],
        "album_chronology": [
            {"album_id": 1, "release_year": 1960},
        ],
    }

    profile.update(overrides)

    return profile


def make_activity(**overrides):
    activity = {
        "artist_id": 1,
        "boundary_conflicts": [],
        "plausible_release_years": [1960],
        "boundaries": {
            "birth": {
                "status": "resolved",
                "interval": (1920, 1920),
            },
            "death": {
                "status": "resolved",
                "interval": (1990, 1990),
            },
        },
    }

    activity.update(overrides)

    return activity


# --------------------------------------------------
# Location interval resolution
# --------------------------------------------------


def test_undated_location():
    assert resolve_location_interval(
        make_location()
    ) == {
        "status": "undated",
        "interval": None,
    }


def test_dated_point():
    location = make_location(
        qualifiers={
            "P585": [make_qualifier("P585", 1960)],
        }
    )

    assert resolve_location_interval(location) == {
        "status": "dated",
        "interval": (1960, 1960),
    }


def test_dated_interval():
    location = make_location(
        qualifiers={
            "P580": [make_qualifier("P580", 1955)],
            "P582": [make_qualifier("P582", 1965)],
        }
    )

    assert resolve_location_interval(location) == {
        "status": "dated",
        "interval": (1955, 1965),
    }


@pytest.mark.parametrize(
    "qualifiers",
    [
        {"P580": [make_qualifier("P580", 1950)]},
        {"P582": [make_qualifier("P582", 1970)]},
        {"P585": [make_qualifier("P585", 1960, 8)]},
        {
            "P580": [make_qualifier("P580", 1970)],
            "P582": [make_qualifier("P582", 1950)],
        },
        {
            "P585": [
                make_qualifier("P585", 1950),
                make_qualifier("P585", 1960),
            ],
        },
        {
            "P580": [make_qualifier("P580", 1950)],
            "P585": [make_qualifier("P585", 1960)],
        },
        {"P585": []},
        {"P585": [None]},
        "invalid",
    ],
)
def test_uncertain_location_intervals(qualifiers):
    result = resolve_location_interval(
        make_location(qualifiers=qualifiers)
    )

    assert result["status"] == "uncertain"
    assert result["interval"] is None


# --------------------------------------------------
# Temporal overlap
# --------------------------------------------------


@pytest.mark.parametrize(
    "intervals,expected",
    [
        ((1950, 1970, 1960, 1980), 11),
        ((1950, 1970, 1960, 1960), 1),
        ((1950, 1960, 1960, 1970), 1),
        ((1950, 1959, 1960, 1970), 0),
        ((1950, 1970, 1940, 1980), 21),
    ],
)
def test_temporal_overlap(intervals, expected):
    result = evaluate_temporal_overlap(*intervals)

    assert result["overlap_years"] == expected


@pytest.mark.parametrize(
    "intervals",
    [
        (None, 1970, 1950, 1960),
        (1950, None, 1950, 1960),
        (1950, 1970, None, 1960),
        (1950, 1970, 1950, None),
    ],
)
def test_missing_temporal_boundaries(intervals):
    result = evaluate_temporal_overlap(*intervals)

    assert result["status"] == "uncertain"


@pytest.mark.parametrize(
    "intervals",
    [
        (1970, 1950, 1950, 1960),
        (1950, 1970, 1960, 1950),
    ],
)
def test_reversed_intervals(intervals):
    with pytest.raises(ValueError):
        evaluate_temporal_overlap(*intervals)


# --------------------------------------------------
# Evidence classification
# --------------------------------------------------


@pytest.mark.parametrize(
    "property_name",
    ["work_location", "residence"],
)
def test_strong_context_match(property_name):
    location = make_location(
        property_name=property_name,
        qualifiers={
            "P580": [make_qualifier("P580", 1955)],
            "P582": [make_qualifier("P582", 1965)],
        },
    )

    result = match_location_to_scope(
        location,
        make_activity(plausible_release_years=[]),
        make_scope(),
    )

    assert result["evidence_level"] == "strong"
    assert result["temporal_overlap"]["overlap_years"] == 11


@pytest.mark.parametrize(
    "property_name",
    ["work_location", "residence"],
)
def test_moderate_context_match(property_name):
    result = match_location_to_scope(
        make_location(property_name=property_name),
        make_activity(),
        make_scope(),
    )

    assert result["evidence_level"] == "moderate"
    assert result["overlapping_release_years"] == [1960]


@pytest.mark.parametrize(
    "property_name",
    ["birthplace", "country_of_origin"],
)
def test_contextual_match(property_name):
    result = match_location_to_scope(
        make_location(property_name=property_name),
        make_activity(),
        make_scope(),
    )

    assert result["evidence_level"] == "contextual"


@pytest.mark.parametrize(
    "property_name",
    [
        "citizenship",
        "deathplace",
        "formation_location",
        "location",
        "genre",
    ],
)
def test_unsupported_location_properties(property_name):
    assert match_location_to_scope(
        make_location(property_name=property_name),
        make_activity(),
        make_scope(),
    ) is None


# --------------------------------------------------
# Unsupported matches
# --------------------------------------------------


def test_different_geography():
    assert match_location_to_scope(
        make_location(entity_id=999),
        make_activity(),
        make_scope(),
    ) is None


def test_no_release_overlap():
    assert match_location_to_scope(
        make_location(),
        make_activity(plausible_release_years=[1980]),
        make_scope(),
    ) is None


def test_missing_release_evidence():
    assert match_location_to_scope(
        make_location(),
        make_activity(plausible_release_years=[]),
        make_scope(),
    ) is None


def test_uncertain_location_not_treated_as_undated():
    location = make_location(
        qualifiers={
            "P580": [make_qualifier("P580", 1950)],
        }
    )

    assert match_location_to_scope(
        location,
        make_activity(),
        make_scope(),
    ) is None


def test_dated_location_outside_scope():
    location = make_location(
        qualifiers={
            "P585": [make_qualifier("P585", 1980)],
        }
    )

    assert match_location_to_scope(
        location,
        make_activity(),
        make_scope(),
    ) is None


def test_inconsistent_activity_boundaries():
    assert match_location_to_scope(
        make_location(),
        make_activity(
            boundary_conflicts=["reversed_career"]
        ),
        make_scope(),
    ) is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"start_year": None},
        {"end_year": None},
    ],
)
def test_incomplete_scope_boundaries(overrides):
    assert match_location_to_scope(
        make_location(),
        make_activity(),
        make_scope(**overrides),
    ) is None


def test_dated_presence_after_death():
    location = make_location(
        qualifiers={
            "P585": [make_qualifier("P585", 2000)],
        }
    )

    assert match_location_to_scope(
        location,
        make_activity(),
        make_scope(
            start_year=2000,
            end_year=2000,
        ),
    ) is None


def test_causal_influence_not_inferred():
    result = match_location_to_scope(
        make_location(),
        make_activity(),
        make_scope(),
    )

    assert result["causal_influence_established"] is False
    assert (
        result["relationship_type"]
        == "shared_historical_context"
    )


def test_source_evidence_preserved():
    location = make_location()
    scope = make_scope()

    result = match_location_to_scope(
        location,
        make_activity(),
        scope,
    )

    assert result["location_evidence"] == location
    assert result["scope_evidence"] == scope


# --------------------------------------------------
# Complete artist matching
# --------------------------------------------------


def test_scope_index():
    scopes = [
        make_scope(scope_id=1),
        make_scope(scope_id=2),
        make_scope(
            scope_id=3,
            geographical_entity_id=999,
        ),
    ]

    index = index_context_scopes(scopes)

    assert len(index[100]) == 2
    assert len(index[999]) == 1


def test_empty_scope_index():
    assert index_context_scopes([]) == {}


def test_complete_artist_match():
    matches = match_artist_contexts(
        make_profile(),
        index_context_scopes([make_scope()]),
    )

    assert len(matches) == 1
    assert matches[0]["artist_id"] == 1
    assert matches[0]["evidence_level"] == "moderate"


def test_empty_artist_locations():
    assert match_artist_contexts(
        make_profile(locations=[]),
        index_context_scopes([make_scope()]),
    ) == []


def test_no_available_contexts():
    assert match_artist_contexts(
        make_profile(),
        {},
    ) == []


def test_posthumous_release_cannot_support_match():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 2000},
        ]
    )

    scope = make_scope(
        start_year=2000,
        end_year=2000,
    )

    assert match_artist_contexts(
        profile,
        index_context_scopes([scope]),
    ) == []


def test_matches_sorted_by_evidence_strength():
    profile = make_profile(
        locations=[
            make_location(property_name="birthplace"),
            make_location(property_name="work_location"),
            make_location(
                property_name="residence",
                qualifiers={
                    "P585": [
                        make_qualifier("P585", 1960)
                    ],
                },
            ),
        ],
    )

    matches = match_artist_contexts(
        profile,
        index_context_scopes([make_scope()]),
    )

    assert [
        match["evidence_level"]
        for match in matches
    ] == [
        "strong",
        "moderate",
        "contextual",
    ]


def test_multiple_supporting_statements_preserved():
    profile = make_profile(
        locations=[
            make_location(property_name="work_location"),
            make_location(property_name="residence"),
        ]
    )

    matches = match_artist_contexts(
        profile,
        index_context_scopes([make_scope()]),
    )

    assert len(matches) == 2

@pytest.mark.parametrize(
    "property_id",
    ["P580", "P582", "P585"],
)
def test_unsupported_calendar_qualifier(property_id):
    qualifiers = {
        "P580": [make_qualifier("P580", 1950)],
        "P582": [make_qualifier("P582", 1970)],
    }

    if property_id == "P585":
        qualifiers = {
            "P585": [make_qualifier("P585", 1960)],
        }

    qualifiers[property_id][0]["datavalue"]["value"][
        "calendarmodel"
    ] = "unsupported_calendar"

    result = resolve_location_interval(
        make_location(qualifiers=qualifiers)
    )

    assert result == {
        "status": "uncertain",
        "interval": None,
    }


def test_uninterpretable_end_date():
    qualifiers = {
        "P580": [make_qualifier("P580", 1950)],
        "P582": [{
            "snaktype": "somevalue",
            "datatype": "time",
        }],
    }

    result = resolve_location_interval(
        make_location(qualifiers=qualifiers)
    )

    assert result["status"] == "uncertain"
    assert result["interval"] is None