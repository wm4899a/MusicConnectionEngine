"""Tests for release-market historical feature integration."""

import pytest

from ml.album_catalog_history import (
    build_album_catalog_features,
)

from data_pipeline.historical.evidence import (
    CATALOG_EVIDENCE_WEIGHT,
    RELEASE_MARKET_EVIDENCE_WEIGHT,
    calculate_historical_evidence_weight,
)


def market_record(**overrides):
    return {
        "album_id": 100,
        "release_id": 500,
        "release_year": 1970,
        "release_country": "BR",
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Historical context",
        "scope_id": 1,
        "evidence_type": "release_market_overlap",
        "artist_activity_established": False,
        **overrides,
    }


def catalog_record(**overrides):
    return {
        "artist_id": 1,
        "album_id": 100,
        "release_year": 1970,
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Historical context",
        "scope_id": 1,
        "evidence_type": "catalog_country_release_overlap",
        **overrides,
    }


def build(market=(), catalog=(), contextual=()):
    return build_album_catalog_features(
        [100, 101],
        catalog,
        specificity_strength=0.0,
        contextual_records=contextual,
        release_market_records=market,
    )


def test_market_evidence_weight():
    assert calculate_historical_evidence_weight({
        "release_market_evidence": [market_record()]
    }) == RELEASE_MARKET_EVIDENCE_WEIGHT


def test_market_evidence_enters_album_matrix():
    model = build(market=[market_record()])

    assert model["features"]["matrix"][0, 0] == (
        RELEASE_MARKET_EVIDENCE_WEIGHT
    )


def test_unmatched_album_remains_unrepresented():
    model = build(market=[market_record()])

    assert model["features"]["available"].tolist() == [
        True, False
    ]


def test_unknown_album_excluded():
    model = build(market=[
        market_record(album_id=999)
    ])

    assert model["features"]["matrix"].nnz == 0


def test_duplicate_market_evidence_not_accumulated():
    model = build(market=[market_record()] * 50)

    assert len(model["evidence_index"][(100, 10)]) == 1

    assert model["features"]["matrix"][0, 0] == 0.10


def test_distinct_editions_preserved():
    model = build(market=[
        market_record(release_id=500),
        market_record(release_id=501),
    ])

    assert len(model["evidence_index"][(100, 10)]) == 2

    assert model["features"]["matrix"][0, 0] == 0.10


def test_market_evidence_outweighs_catalog_evidence():
    model = build(
        market=[market_record()],
        catalog=[catalog_record()],
    )

    assert model["features"]["matrix"][0, 0] == 0.10

    assert len(model["evidence_index"][(100, 10)]) == 2


@pytest.mark.parametrize("level, expected", [
    ("strong", 0.75),
    ("moderate", 0.45),
    ("contextual", 0.15),
])
def test_contextual_evidence_retains_priority(level, expected):

    contextual = catalog_record(
        evidence_type="artist_context_release_overlap",
        evidence_level=level,
    )

    model = build(
        market=[market_record()],
        contextual=[contextual],
    )

    assert model["features"]["matrix"][0, 0] == (
        pytest.approx(expected)
    )


def test_market_provenance_preserved():
    record = market_record()

    model = build(market=[record])

    assert model["evidence_index"][(100, 10)] == [
        record
    ]


def test_artist_identity_not_fabricated():
    model = build(market=[market_record()])

    record = model["evidence_index"][(100, 10)][0]

    assert "artist_id" not in record
    assert not record["artist_activity_established"]


def test_separate_contexts_preserved():
    model = build(market=[
        market_record(),
        market_record(
            context_entity_id=20,
            context_label="Second context",
        ),
    ])

    assert model["features"]["matrix"].nnz == 2


def test_market_weight_ordering():
    assert (
        0 < CATALOG_EVIDENCE_WEIGHT
        < RELEASE_MARKET_EVIDENCE_WEIGHT
        < 0.15
    )


def test_distinct_edition_years_preserved():
    model = build(market=[
        market_record(release_id=500, release_year=1970),
        market_record(release_id=501, release_year=1975),
    ])

    records = model["evidence_index"][(100, 10)]

    assert {r["release_year"] for r in records} == {
        1970, 1975
    }
