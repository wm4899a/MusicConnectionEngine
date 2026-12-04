"""Validate conservative catalog evidence integration."""

import pytest

from data_pipeline.historical.evidence import (
    CATALOG_EVIDENCE_WEIGHT,
    calculate_historical_evidence_weight,
    merge_historical_evidence,
)

from ml.historical_features import (
    build_historical_feature_matrix,
)


def catalog_record(**overrides):
    return {
        "artist_id": 1,
        "album_id": 100,
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Test historical context",
        "scope_id": 1,
        "release_year": 1970,
        "catalog_country": "BR",
        "evidence_type": "catalog_country_release_overlap",
        "evidence_level": "contextual",
        "historical_presence_established": False,
        "participation_established": False,
        "causal_influence_established": False,
        **overrides,
    }


def contextual_record(level="strong"):
    return {
        "artist_id": 1,
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Test historical context",
        "evidence_level": level,
        "matched_years": [1970],
        "statement_ids": [],
    }


def test_catalog_evidence_has_positive_weight():
    connection = merge_historical_evidence(
        [], [], [catalog_record()]
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == CATALOG_EVIDENCE_WEIGHT


def test_catalog_evidence_distinct_from_other_evidence():
    connection = merge_historical_evidence(
        [], [], [catalog_record()]
    )[0]

    assert connection["has_catalog_evidence"]
    assert not connection["has_direct_evidence"]
    assert not connection["has_contextual_evidence"]
    assert connection["strongest_contextual_level"] is None


def test_duplicate_records_do_not_accumulate():
    record = catalog_record()

    connection = merge_historical_evidence(
        [], [], [record] * 50
    )[0]

    assert len(connection["catalog_evidence"]) == 1

    assert calculate_historical_evidence_weight(
        connection
    ) == CATALOG_EVIDENCE_WEIGHT


def test_multiple_albums_do_not_inflate_weight():
    records = [
        catalog_record(album_id=i)
        for i in range(100, 150)
    ]

    connection = merge_historical_evidence(
        [], [], records
    )[0]

    assert len(connection["catalog_evidence"]) == 50

    assert calculate_historical_evidence_weight(
        connection
    ) == CATALOG_EVIDENCE_WEIGHT


@pytest.mark.parametrize("level, expected", [
    ("strong", 0.75),
    ("moderate", 0.45),
    ("contextual", 0.15),
])
def test_existing_contextual_weight_preserved(level, expected):

    connection = merge_historical_evidence(
        [contextual_record(level)],
        [],
        [catalog_record()],
    )[0]

    assert calculate_historical_evidence_weight(
        connection
    ) == expected


def test_direct_verified_evidence_retains_priority():
    connection = {
        "catalog_evidence": [catalog_record()],
        "direct_evidence": [
            {
                "independently_verified": True,
                "review_status": "verified",
            }
        ],
    }

    assert calculate_historical_evidence_weight(
        connection
    ) == 1.0


def test_invalid_catalog_evidence_type_excluded():
    assert merge_historical_evidence(
        [],
        [],
        [catalog_record(evidence_type="unsupported")],
    ) == []


def test_catalog_provenance_preserved():
    record = catalog_record()

    connection = merge_historical_evidence(
        [], [], [record]
    )[0]

    assert connection["catalog_evidence"] == [record]

    assert not connection["causal_influence_established"]


def test_distinct_contexts_preserved():
    connections = merge_historical_evidence(
        [],
        [],
        [
            catalog_record(context_entity_id=10),
            catalog_record(context_entity_id=20),
        ],
    )

    assert len(connections) == 2


def test_missing_catalog_evidence_preserves_default():
    assert calculate_historical_evidence_weight({}) == 0.0


def test_catalog_evidence_enters_feature_matrix():
    connections = merge_historical_evidence(
        [], [], [catalog_record()]
    )

    features = build_historical_feature_matrix(
        [1, 2],
        connections,
    )

    assert features["matrix"].shape == (2, 1)

    assert features["matrix"][0, 0] == (
        CATALOG_EVIDENCE_WEIGHT
    )

    assert features["matrix"][1, 0] == 0
    assert features["available"].tolist() == [True, False]


def test_catalog_evidence_does_not_override_strong_feature():
    connections = merge_historical_evidence(
        [contextual_record()],
        [],
        [catalog_record()],
    )

    features = build_historical_feature_matrix(
        [1],
        connections,
    )

    assert features["matrix"][0, 0] == 0.75


def test_catalog_weight_below_existing_contextual_weights():
    assert 0 < CATALOG_EVIDENCE_WEIGHT < 0.15
