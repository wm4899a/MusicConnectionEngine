import pytest

from data_pipeline.historical.geography import (
    build_geographical_adjacency,
)

from data_pipeline.historical.geographical_matching import (
    get_geographical_candidates,
    adjust_evidence_level,
)

from data_pipeline.historical.context_matching import (
    match_artist_contexts_hierarchical,
)

from data_pipeline.historical.context_repository import (
    index_context_scopes,
)


def make_qualifier(property_id, year):
    return {
        "snaktype": "value",
        "property": property_id,
        "datatype": "time",
        "datavalue": {
            "type": "time",
            "value": {
                "time": f"+{year:04d}-01-01T00:00:00Z",
                "precision": 9,
                "before": 0,
                "after": 0,
                "timezone": 0,
                "calendarmodel": (
                    "http://www.wikidata.org/entity/Q1985727"
                ),
            },
        },
    }


def make_relationship(source=100, target=200, **overrides):
    relationship = {
        "source_entity_id": source,
        "target_entity_id": target,
        "relationship_type": "administrative_location",
        "statement_rank": "normal",
        "wikidata_statement_id": f"Q{source}${target}",
        "qualifiers": {},
        "source_name": "Wikidata",
        "source_url": f"https://www.wikidata.org/wiki/Q{source}",
        "source_references": [],
    }

    relationship.update(overrides)

    return relationship


def make_dated_relationship(
    source=100,
    target=200,
    start=1900,
    end=2000,
):
    return make_relationship(
        source,
        target,
        qualifiers={
            "P580": [make_qualifier("P580", start)],
            "P582": [make_qualifier("P582", end)],
        },
    )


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
        "context_entity_id": 900,
        "context_type": "historical_event",
        "context_label": "Example historical event",
        "geographical_entity_id": 200,
        "geographical_label": "Example region",
        "scope_type": "affected_region",
        "start_year": 1960,
        "end_year": 1970,
        "scope_source_name": "Historical source",
        "scope_source_url": "https://example.org/history",
    }

    scope.update(overrides)

    return scope


def make_profile(**overrides):
    profile = {
        "artist_id": 1,
        "locations": [make_location()],
        "activity_boundaries": [],
        "lifespan_boundaries": [],
        "album_chronology": [
            {"album_id": 1, "release_year": 1965},
        ],
    }

    profile.update(overrides)

    return profile


def run_matching(profile, relationships, scopes=None):
    return match_artist_contexts_hierarchical(
        profile,
        index_context_scopes(
            [make_scope()] if scopes is None else scopes
        ),
        build_geographical_adjacency(relationships),
    )


# --------------------------------------------------
# Geographical candidate retrieval
# --------------------------------------------------


def test_exact_geographical_candidate():
    result = get_geographical_candidates(
        100, 1965, {}
    )

    path = result["candidates"][100]

    assert path["validity"] == "exact"
    assert path["depth"] == 0
    assert path["entity_path"] == [100]


def test_undated_parent_candidate():
    adjacency = build_geographical_adjacency([
        make_relationship(),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency
    )

    assert result["candidates"][200]["validity"] == "undated"


def test_valid_historical_parent():
    adjacency = build_geographical_adjacency([
        make_dated_relationship(),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency
    )

    assert result["candidates"][200]["validity"] == "valid"


@pytest.mark.parametrize(
    "year",
    [1800, 1900, 2000, 2020],
)
def test_ineligible_historical_parent(year):
    adjacency = build_geographical_adjacency([
        make_dated_relationship(),
    ])

    result = get_geographical_candidates(
        100, year, adjacency
    )

    assert 200 not in result["candidates"]


def test_multiple_hierarchy_levels():
    adjacency = build_geographical_adjacency([
        make_relationship(100, 200),
        make_relationship(200, 300),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency
    )

    path = result["candidates"][300]

    assert path["entity_path"] == [100, 200, 300]
    assert path["depth"] == 2


def test_reverse_traversal_prohibited():
    adjacency = build_geographical_adjacency([
        make_relationship(100, 200),
    ])

    result = get_geographical_candidates(
        200, 1965, adjacency
    )

    assert 100 not in result["candidates"]


def test_depth_limit():
    adjacency = build_geographical_adjacency([
        make_relationship(100, 200),
        make_relationship(200, 300),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency, max_depth=1
    )

    assert 200 in result["candidates"]
    assert 300 not in result["candidates"]


def test_valid_path_preferred_over_undated():
    adjacency = build_geographical_adjacency([
        make_relationship(),
        make_dated_relationship(),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency
    )

    assert result["candidates"][200]["validity"] == "valid"


def test_mixed_validity_path_excluded():
    adjacency = build_geographical_adjacency([
        make_dated_relationship(100, 200),
        make_relationship(200, 300),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency
    )

    assert 200 in result["candidates"]
    assert 300 not in result["candidates"]


def test_partial_containment_excluded():
    adjacency = build_geographical_adjacency([
        make_relationship(
            qualifiers={"P518": [{}]},
        ),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency
    )

    assert 200 not in result["candidates"]


def test_country_relationship_is_terminal():
    adjacency = build_geographical_adjacency([
        make_relationship(
            100,
            200,
            relationship_type="country",
        ),
        make_relationship(200, 300),
    ])

    result = get_geographical_candidates(
        100, 1965, adjacency
    )

    assert 200 in result["candidates"]
    assert 300 not in result["candidates"]


# --------------------------------------------------
# Evidence adjustment
# --------------------------------------------------


@pytest.mark.parametrize(
    "level,validity,expected",
    [
        ("strong", "exact", "strong"),
        ("moderate", "exact", "moderate"),
        ("contextual", "exact", "contextual"),
        ("strong", "valid", "strong"),
        ("moderate", "valid", "moderate"),
        ("contextual", "valid", "contextual"),
        ("strong", "undated", "moderate"),
        ("moderate", "undated", "contextual"),
        ("contextual", "undated", "contextual"),
    ],
)
def test_evidence_adjustment(level, validity, expected):
    assert adjust_evidence_level(
        level,
        {"validity": validity},
    ) == expected


@pytest.mark.parametrize(
    "validity",
    ["invalid", "uncertain", "unknown"],
)
def test_unsupported_geographical_validity(validity):
    with pytest.raises(ValueError):
        adjust_evidence_level(
            "strong",
            {"validity": validity},
        )


# --------------------------------------------------
# Historical context integration
# --------------------------------------------------


def test_exact_match_preserved():
    matches = run_matching(
        make_profile(),
        [],
        [make_scope(geographical_entity_id=100)],
    )

    assert len(matches) == 1
    assert matches[0]["evidence_level"] == "moderate"
    assert matches[0]["geographical_match_type"] == "exact"


def test_hierarchical_match():
    matches = run_matching(
        make_profile(),
        [make_relationship()],
    )

    assert len(matches) == 1
    assert matches[0]["geographical_match_type"] == "hierarchical"
    assert matches[0]["evidence_level"] == "contextual"
    assert matches[0]["original_evidence_level"] == "moderate"


def test_valid_hierarchy_preserves_strength():
    matches = run_matching(
        make_profile(),
        [make_dated_relationship()],
    )

    assert matches[0]["evidence_level"] == "moderate"


def test_original_location_preserved():
    matches = run_matching(
        make_profile(),
        [make_relationship()],
    )

    match = matches[0]

    assert match["location_evidence"]["entity_id"] == 100
    assert match["original_geographical_entity_id"] == 100
    assert match["geographical_entity_id"] == 200


def test_geographical_provenance_preserved():
    relationship = make_relationship()

    matches = run_matching(
        make_profile(),
        [relationship],
    )

    assert (
        matches[0]["geographical_path"]["relationships"]
        == [relationship]
    )


def test_invalid_hierarchy_excluded():
    matches = run_matching(
        make_profile(),
        [
            make_dated_relationship(
                start=1980,
                end=2000,
            )
        ],
    )

    assert matches == []


def test_uncertain_hierarchy_excluded():
    relationship = make_relationship(
        qualifiers={
            "P580": [make_qualifier("P580", 1900)],
        }
    )

    assert run_matching(
        make_profile(),
        [relationship],
    ) == []


def test_no_temporal_overlap():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1980},
        ]
    )

    assert run_matching(
        profile,
        [make_relationship()],
    ) == []


def test_dated_presence_without_releases():
    profile = make_profile(
        locations=[
            make_location(
                qualifiers={
                    "P585": [
                        make_qualifier("P585", 1965),
                    ]
                }
            )
        ],
        album_chronology=[],
    )

    matches = run_matching(
        profile,
        [make_dated_relationship()],
    )

    assert len(matches) == 1
    assert matches[0]["evidence_level"] == "strong"
    assert matches[0]["matched_year"] == 1965


def test_undated_hierarchy_downgrades_dated_presence():
    profile = make_profile(
        locations=[
            make_location(
                qualifiers={
                    "P585": [
                        make_qualifier("P585", 1965),
                    ]
                }
            )
        ],
        album_chronology=[],
    )

    matches = run_matching(
        profile,
        [make_relationship()],
    )

    assert matches[0]["original_evidence_level"] == "strong"
    assert matches[0]["evidence_level"] == "moderate"


def test_only_historically_valid_years_matched():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1962},
            {"album_id": 2, "release_year": 1968},
        ]
    )

    matches = run_matching(
        profile,
        [
            make_dated_relationship(
                start=1965,
                end=1980,
            )
        ],
    )

    assert [
        match["matched_year"]
        for match in matches
    ] == [1968]


def test_multiple_matching_years_preserved():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1962},
            {"album_id": 2, "release_year": 1968},
        ]
    )

    matches = run_matching(
        profile,
        [make_relationship()],
    )

    assert [
        match["matched_year"]
        for match in matches
    ] == [1962, 1968]


def test_citizenship_excluded():
    profile = make_profile(
        locations=[
            make_location(property_name="citizenship"),
        ]
    )

    assert run_matching(
        profile,
        [make_relationship()],
    ) == []


def test_no_causal_inference():
    matches = run_matching(
        make_profile(),
        [make_relationship()],
    )

    assert all(
        match["causal_influence_established"] is False
        for match in matches
    )


def test_empty_context_collection():
    assert run_matching(
        make_profile(),
        [make_relationship()],
        scopes=[],
    ) == []

def make_career_profile(**overrides):
    profile = make_profile(
        activity_boundaries=[
            {
                "property_name": "work_period_start",
                "start_year": 1960,
                "end_year": 1960,
            },
            {
                "property_name": "work_period_end",
                "start_year": 1980,
                "end_year": 1980,
            },
        ],
        album_chronology=[],
    )

    profile.update(overrides)

    return profile

def run_career_matching(
        profile,
        relationships,
        scopes=None,
        enabled=True,
):
    return match_artist_contexts_hierarchical(
        profile,
        index_context_scopes(
            [make_scope()] if scopes is None else scopes
        ),
        build_geographical_adjacency(relationships),
        include_career_intervals=enabled,
    )

def test_career_matching_disabled_by_default():
    matches = run_matching(
        make_career_profile(),
        [make_relationship()],
    )

    assert matches == []

def test_career_matching_explicitly_disabled():
    matches = run_career_matching(
        make_career_profile(),
        [make_relationship()],
        enabled=False,
    )

    assert matches == []

def test_career_only_match():
    matches = run_career_matching(
        make_career_profile(),
        [make_relationship()],
    )

    assert len(matches) == 11

    assert all(
        match["evidence_level"] == "contextual"
        for match in matches
    )

def test_career_only_temporal_provenance():
    matches = run_career_matching(
        make_career_profile(),
        [make_relationship()],
    )

    assert all(
        match["temporal_evidence_type"]
        == "documented_career_interval"
        for match in matches
    )

    assert all(
        match["career_evidence"]["career_overlap"]
        is not None
        for match in matches
    )

@pytest.mark.parametrize(
    "property_name",
    [
        "work_location",
        "residence",
        "birthplace",
        "country_of_origin",
    ],
)
def test_career_only_evidence_remains_contextual(
        property_name,
):
    profile = make_career_profile(
        locations=[
            make_location(property_name=property_name),
        ]
    )

    matches = run_career_matching(
        profile,
        [make_dated_relationship()],
    )

    assert matches

    assert all(
        match["evidence_level"] == "contextual"
        for match in matches
    )

def test_career_only_exact_location():
    matches = run_career_matching(
        make_career_profile(),
        [],
        scopes=[
            make_scope(geographical_entity_id=100),
        ],
    )

    assert matches

    assert all(
        match["geographical_match_type"] == "exact"
        and match["evidence_level"] == "contextual"
        for match in matches
    )

def test_release_evidence_preserved():
    profile = make_career_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1965},
        ]
    )

    matches = run_career_matching(
        profile,
        [make_dated_relationship()],
    )

    release_match = next(
        match
        for match in matches
        if match["matched_year"] == 1965
    )

    assert release_match["evidence_level"] == "moderate"

    assert (
            release_match["temporal_evidence_type"]
            == "observed_release"
    )

    assert release_match["overlapping_release_years"] == [
        1965
    ]

def test_release_and_career_years_not_duplicated():
    profile = make_career_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1965},
        ]
    )

    matches = run_career_matching(
        profile,
        [make_relationship()],
    )

    years = [
        match["matched_year"]
        for match in matches
    ]

    assert len(years) == len(set(years))
    assert len(years) == 11

def test_career_only_matches_have_no_release_evidence():
    matches = run_career_matching(
        make_career_profile(),
        [make_relationship()],
    )

    assert all(
        match["overlapping_release_years"] == []
        for match in matches
    )

def test_career_outside_context_period():
    matches = run_career_matching(
        make_career_profile(),
        [make_relationship()],
        scopes=[
            make_scope(
                start_year=1990,
                end_year=2000,
            ),
        ],
    )

    assert matches == []

def test_career_matching_respects_historical_geography():
    matches = run_career_matching(
        make_career_profile(),
        [
            make_dated_relationship(
                start=1965,
                end=1980,
            ),
        ],
    )

    assert [
               match["matched_year"]
               for match in matches
           ] == list(range(1966, 1971))

def test_career_matching_excludes_citizenship():
    profile = make_career_profile(
        locations=[
            make_location(property_name="citizenship"),
        ]
    )

    assert run_career_matching(
        profile,
        [make_relationship()],
    ) == []

def test_career_matching_excludes_uncertain_location():
    profile = make_career_profile(
        locations=[
            make_location(
                qualifiers={
                    "P580": [
                        make_qualifier("P580", 1960),
                    ],
                }
            ),
        ]
    )

    assert run_career_matching(
        profile,
        [make_relationship()],
    ) == []

def test_dated_presence_retains_strong_evidence():
    profile = make_career_profile(
        locations=[
            make_location(
                qualifiers={
                    "P585": [
                        make_qualifier("P585", 1965),
                    ],
                }
            ),
        ]
    )

    matches = run_career_matching(
        profile,
        [make_dated_relationship()],
    )

    assert len(matches) == 1
    assert matches[0]["evidence_level"] == "strong"

    assert (
            matches[0]["temporal_evidence_type"]
            == "dated_location"
    )

def test_career_matching_preserves_original_location():
    matches = run_career_matching(
        make_career_profile(),
        [make_relationship()],
    )

    assert all(
        match["location_evidence"]["entity_id"] == 100
        and match["geographical_entity_id"] == 200
        for match in matches
    )

def test_career_matching_does_not_infer_causality():
    matches = run_career_matching(
        make_career_profile(),
        [make_relationship()],
    )

    assert matches

    assert all(
        match["causal_influence_established"] is False
        for match in matches
    )