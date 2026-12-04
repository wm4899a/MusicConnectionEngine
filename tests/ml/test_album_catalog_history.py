"""Tests for album-specific historical feature construction."""

import pytest

from ml.album_catalog_history import (
    build_album_catalog_features,
)

from data_pipeline.historical.evidence import (
    CATALOG_EVIDENCE_WEIGHT,
)


def record(**overrides):
    return {
        "artist_id": 1,
        "album_id": 100,
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Example historical context",
        "scope_id": 1,
        "release_year": 1970,
        "evidence_type": "catalog_country_release_overlap",
        **overrides,
    }


def build(records, album_ids=(100, 101)):
    return build_album_catalog_features(
        album_ids,
        records,
        specificity_strength=0.0,
    )


def test_album_feature_construction():
    model = build([record()])
    features = model["features"]

    assert features["matrix"].shape == (2, 1)

    assert features["matrix"][0, 0] == pytest.approx(
        CATALOG_EVIDENCE_WEIGHT
    )

    assert model["entity_type"] == "album"


def test_unmatched_album_has_no_inherited_evidence():
    features = build([record()])["features"]

    assert features["matrix"][1, 0] == 0
    assert features["available"].tolist() == [True, False]


def test_unknown_album_excluded():
    model = build([record(album_id=999)])

    assert model["features"]["matrix"].nnz == 0
    assert model["evidence_index"] == {}


def test_duplicate_evidence_not_accumulated():
    model = build([record()] * 50)

    assert len(model["evidence_index"][(100, 10)]) == 1

    assert model["features"]["matrix"][0, 0] == (
        CATALOG_EVIDENCE_WEIGHT
    )


def test_multiple_credited_artists_do_not_inflate_weight():
    model = build([
        record(artist_id=1),
        record(artist_id=2),
    ])

    assert len(model["evidence_index"][(100, 10)]) == 2

    assert model["features"]["matrix"][0, 0] == (
        CATALOG_EVIDENCE_WEIGHT
    )


def test_unsupported_evidence_excluded():
    model = build([
        record(evidence_type="artist_inherited_history")
    ])

    assert model["features"]["matrix"].nnz == 0


def test_multiple_historical_contexts():
    model = build([
        record(),
        record(
            context_entity_id=20,
            context_label="Another historical context",
        ),
    ])

    assert model["features"]["matrix"].shape == (2, 2)
    assert model["features"]["matrix"].nnz == 2


def test_original_artist_provenance_preserved():
    evidence = record(artist_id=42)

    model = build([evidence])

    assert model["evidence_index"][(100, 10)] == [
        evidence
    ]


def test_specificity_weighting_remains_bounded():
    model = build_album_catalog_features(
        [100, 101],
        [
            record(),
            record(album_id=101),
            record(context_entity_id=20),
        ],
    )

    matrix = model["features"]["matrix"]

    assert matrix.nnz == 3
    assert matrix.data.min() > 0
    assert matrix.data.max() <= CATALOG_EVIDENCE_WEIGHT


def test_empty_album_catalog():
    model = build([], album_ids=[])

    assert model["features"]["matrix"].shape == (0, 0)
    assert model["evidence_index"] == {}
