"""Tests for year-specific contextual album evidence."""

from unittest.mock import patch

import pytest

from data_pipeline.historical.album_context import (
    match_album_contexts,
)

from ml.album_catalog_history import (
    build_album_catalog_features,
)


def historical_match(**overrides):
    return {
        "artist_id": 1,
        "context_entity_id": 10,
        "context_type": "historical_period",
        "context_label": "Test context",
        "scope_id": 1,
        "matched_year": 1970,
        "evidence_level": "moderate",
        "scope_evidence": {
            "start_year": 1964,
            "end_year": 1985,
        },
        **overrides,
    }


def release(album_id=100, year=1970, status="plausible_release"):
    return {
        "album_id": album_id,
        "release_year": year,
        "activity_status": status,
    }


def match(releases, matches=None, conflicts=()):
    with patch(
        "data_pipeline.historical.album_context.infer_artist_activity",
        return_value={
            "classified_releases": releases,
            "boundary_conflicts": list(conflicts),
        },
    ):
        return match_album_contexts(
            {"artist_id": 1},
            matches if matches is not None else [
                historical_match()
            ],
        )


def test_same_year_album_matches():
    assert len(match([release()])) == 1


def test_unrelated_album_excluded():
    results = match([
        release(),
        release(album_id=101, year=1990),
    ])

    assert [r["album_id"] for r in results] == [100]


def test_context_overlap_alone_insufficient():
    assert match([release(year=1975)]) == []


def test_posthumous_release_excluded():
    assert match([
        release(status="posthumous")
    ]) == []


def test_wrong_artist_excluded():
    assert match(
        [release()],
        [historical_match(artist_id=2)],
    ) == []


def test_missing_matched_year_excluded():
    assert match(
        [release()],
        [historical_match(matched_year=None)],
    ) == []


def test_invalid_scope_overlap_excluded():
    assert match(
        [release()],
        [historical_match(
            scope_evidence={
                "start_year": 1980,
                "end_year": 1990,
            }
        )],
    ) == []


def test_conflicting_chronology_excluded():
    assert match(
        [release()],
        conflicts=["reversed_lifespan"],
    ) == []


def test_unsupported_evidence_level_excluded():
    assert match(
        [release()],
        [historical_match(evidence_level="unknown")],
    ) == []


def test_historical_provenance_preserved():
    result = match([release()])[0]

    assert result["historical_evidence"] == historical_match()
    assert result["chronology_evidence"] == release()
    assert not result["recording_location_established"]
    assert not result["album_participation_established"]
    assert not result["causal_influence_established"]


@pytest.mark.parametrize("level, weight", [
    ("strong", 0.75),
    ("moderate", 0.45),
    ("contextual", 0.15),
])
def test_contextual_album_feature_weight(level, weight):
    records = match(
        [release()],
        [historical_match(evidence_level=level)],
    )

    model = build_album_catalog_features(
        [100, 101],
        [],
        specificity_strength=0.0,
        contextual_records=records,
    )

    matrix = model["features"]["matrix"]

    assert matrix[0, 0] == pytest.approx(weight)
    assert matrix[1, 0] == 0


def test_strongest_evidence_selected_without_summing():
    records = match(
        [release()],
        [
            historical_match(evidence_level="moderate"),
            historical_match(evidence_level="strong"),
        ],
    )

    model = build_album_catalog_features(
        [100],
        [],
        specificity_strength=0.0,
        contextual_records=records * 10,
    )

    assert model["features"]["matrix"][0, 0] == 0.75

    assert len(model["evidence_index"][(100, 10)]) == 2


def test_catalog_and_contextual_evidence_combined():
    contextual = match([release()])

    catalog = {
        **contextual[0],
        "evidence_type": "catalog_country_release_overlap",
    }

    model = build_album_catalog_features(
        [100],
        [catalog],
        specificity_strength=0.0,
        contextual_records=contextual,
    )

    assert model["features"]["matrix"][0, 0] == 0.45

    assert len(model["evidence_index"][(100, 10)]) == 2
