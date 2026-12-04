import json

import numpy as np
import pytest

from ml.album_hybrid_similarity import AlbumSimilarityEngine
from ml.album_sonic_similarity import (
    SonicAlbumEngine,
    FEATURES,
    WEIGHTS,
)


def profile(features, coverage=1.0):
    return {
        "total_recordings": 10,
        "bpm_recordings": int(10 * coverage),
        "coverage": coverage,
        "features": features,
    }


@pytest.fixture
def engine():
    baseline = AlbumSimilarityEngine(
        albums={
            1: "Complete audio",
            2: "Partial audio",
            3: "Different audio",
            4: "Missing audio",
            5: "Low coverage",
        },
        genres={
            album_id: {10}
            for album_id in range(1, 6)
        },
        instruments={},
        genre_parents={},
        instrument_parents={},
    )

    return SonicAlbumEngine(
        baseline,
        {
            1: profile(
                (120, 1.0, 3.0, 0.5, 4.0, 0.6)
            ),
            2: profile(
                (120, 1.0, 3.0, 0.5, 4.0, None)
            ),
            3: profile(
                (180, 1.5, 4.0, 0.8, 5.0, 0.9)
            ),
            5: profile(
                (120, 1.0, 3.0, 0.5, 4.0, 0.6),
                coverage=0.2,
            ),
        },
    )


def recommendation(engine, reference, candidate):
    return next(
        row
        for row in engine.recommend(reference, limit=10)
        if row["album_id"] == candidate
    )


def test_partial_audio_similarity_is_symmetric(engine):
    forward = recommendation(engine, 1, 2)
    reverse = recommendation(engine, 2, 1)

    for key in (
        "audio_observed_similarity",
        "audio_feature_coverage",
        "audio_adjusted_score",
    ):
        assert forward[key] == pytest.approx(reverse[key])

    assert forward["audio_observed_similarity"] == pytest.approx(1)
    assert forward["audio_feature_coverage"] == pytest.approx(5 / 6)
    assert forward["audio_adjusted_score"] == pytest.approx(5 / 6)


def test_missing_audio_is_unavailable(engine):
    result = recommendation(engine, 1, 4)

    assert result["audio_observed_similarity"] is None
    assert result["audio_feature_coverage"] == 0
    assert result["audio_adjusted_score"] == 0
    assert result["audio_feature_contributions"] == []


def test_low_coverage_audio_is_unavailable(engine):
    result = recommendation(engine, 1, 5)

    assert result["audio_observed_similarity"] is None
    assert result["audio_feature_coverage"] == 0
    assert result["audio_eligible"] is False


def test_audio_contributions_reconstruct_scores(engine):
    result = recommendation(engine, 1, 3)
    contributions = result["audio_feature_contributions"]

    assert len(contributions) == len(FEATURES)

    assert sum(
        item["similarity_contribution"]
        for item in contributions
    ) == pytest.approx(result["audio_observed_similarity"])

    assert sum(
        item["adjusted_contribution"]
        for item in contributions
    ) == pytest.approx(result["audio_adjusted_score"])

    for item in contributions:
        assert item["similarity"] == pytest.approx(
            np.exp(-item["normalized_distance"])
        )


def test_genre_contributions_reconstruct_score(engine):
    result = recommendation(engine, 1, 3)

    assert sum(
        item["cosine_contribution"]
        for item in result["genre_contributions"]
    ) == pytest.approx(
        result["genre_similarity"], abs=1e-6
    )


def test_hybrid_score_uses_adjusted_audio(engine):
    result = recommendation(engine, 1, 2)

    expected = (
        WEIGHTS["genre"] * result["genre_similarity"]
        + WEIGHTS["audio"] * result["audio_adjusted_score"]
    ) / (
        WEIGHTS["genre"] + WEIGHTS["audio"]
    )

    assert result["similarity"] == pytest.approx(expected)
    assert result["audio_similarity"] == result["audio_adjusted_score"]


def test_recommendations_are_json_safe(engine):
    for album_id in engine.baseline.album_ids:
        results = engine.recommend(album_id)

        json.dumps(results, allow_nan=False)
