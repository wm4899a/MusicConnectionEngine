from copy import deepcopy

from data_pipeline.historical.context_aggregation import (
    aggregate_context_matches,
)


def make_match(**overrides):
    match = {
        "artist_id": 1,
        "context_entity_id": 100,
        "context_type": "cultural_movement",
        "context_label": "Example movement",
        "scope_id": 10,
        "evidence_level": "moderate",
        "matched_year": 1960,
        "overlapping_release_years": [1960],
        "temporal_overlap": None,
        "location_evidence": {
            "wikidata_statement_id": "Q123$location",
        },
    }

    match.update(overrides)

    return match


def test_empty_matches():
    assert aggregate_context_matches([]) == []


def test_single_match():
    result = aggregate_context_matches([make_match()])

    assert len(result) == 1
    assert result[0]["artist_id"] == 1
    assert result[0]["context_entity_id"] == 100
    assert result[0]["evidence_level"] == "moderate"


def test_multiple_years_aggregate_into_one_context():
    matches = [
        make_match(matched_year=1960),
        make_match(matched_year=1961),
        make_match(matched_year=1962),
    ]

    result = aggregate_context_matches(matches)

    assert len(result) == 1
    assert result[0]["matched_years"] == [1960, 1961, 1962]


def test_strongest_evidence_selected():
    matches = [
        make_match(evidence_level="contextual"),
        make_match(evidence_level="moderate"),
        make_match(evidence_level="strong"),
    ]

    result = aggregate_context_matches(matches)

    assert result[0]["evidence_level"] == "strong"


def test_repeated_evidence_does_not_increase_confidence():
    matches = [make_match() for _ in range(100)]

    result = aggregate_context_matches(matches)

    assert len(result) == 1
    assert result[0]["evidence_level"] == "moderate"
    assert result[0]["evidence_count"] == 100
    assert result[0]["unique_statement_count"] == 1


def test_unique_scope_ids():
    matches = [
        make_match(scope_id=10),
        make_match(scope_id=20),
        make_match(scope_id=10),
    ]

    result = aggregate_context_matches(matches)

    assert result[0]["scope_ids"] == [10, 20]


def test_unique_statement_ids():
    matches = [
        make_match(
            location_evidence={
                "wikidata_statement_id": "statement_a",
            }
        ),
        make_match(
            location_evidence={
                "wikidata_statement_id": "statement_b",
            }
        ),
        make_match(
            location_evidence={
                "wikidata_statement_id": "statement_a",
            }
        ),
    ]

    result = aggregate_context_matches(matches)

    assert result[0]["statement_ids"] == [
        "statement_a",
        "statement_b",
    ]
    assert result[0]["unique_statement_count"] == 2


def test_separate_artists_not_merged():
    matches = [
        make_match(artist_id=1),
        make_match(artist_id=2),
    ]

    assert len(aggregate_context_matches(matches)) == 2


def test_separate_contexts_not_merged():
    matches = [
        make_match(context_entity_id=100),
        make_match(context_entity_id=200),
    ]

    assert len(aggregate_context_matches(matches)) == 2


def test_separate_context_types_not_merged():
    matches = [
        make_match(context_type="cultural_movement"),
        make_match(context_type="historical_period"),
    ]

    assert len(aggregate_context_matches(matches)) == 2


def test_temporal_overlap_years_preserved():
    match = make_match(
        temporal_overlap={
            "status": "overlap",
            "overlap_start": 1958,
            "overlap_end": 1962,
            "overlap_years": 5,
        }
    )

    result = aggregate_context_matches([match])

    assert result[0]["matched_years"] == [
        1958, 1959, 1960, 1961, 1962,
    ]


def test_missing_optional_evidence():
    match = make_match()

    del match["matched_year"]
    del match["overlapping_release_years"]
    del match["location_evidence"]

    result = aggregate_context_matches([match])

    assert result[0]["matched_years"] == []
    assert result[0]["statement_ids"] == []
    assert result[0]["unique_statement_count"] == 0


def test_original_evidence_preserved():
    matches = [
        make_match(evidence_level="strong"),
        make_match(evidence_level="contextual"),
    ]

    result = aggregate_context_matches(matches)

    assert result[0]["evidence"] == matches


def test_original_matches_not_modified():
    matches = [make_match()]
    original = deepcopy(matches)

    aggregate_context_matches(matches)

    assert matches == original


def test_causal_influence_not_inferred():
    result = aggregate_context_matches([
        make_match(evidence_level="strong")
    ])

    assert result[0]["causal_influence_established"] is False
    assert (
        result[0]["relationship_type"]
        == "shared_historical_context"
    )


def test_deterministic_connection_ordering():
    matches = [
        make_match(
            context_entity_id=300,
            evidence_level="contextual",
        ),
        make_match(
            context_entity_id=200,
            evidence_level="strong",
        ),
        make_match(
            context_entity_id=100,
            evidence_level="moderate",
        ),
    ]

    result = aggregate_context_matches(matches)

    assert [
        record["context_entity_id"]
        for record in result
    ] == [200, 100, 300]