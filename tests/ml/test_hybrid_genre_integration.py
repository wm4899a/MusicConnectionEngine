import numpy as np
import pytest

from ml.album_hybrid_similarity import AlbumSimilarityEngine
from ml.genre_features import build_sparse_genre_features


@pytest.fixture
def engine():
    return AlbumSimilarityEngine(
        albums={
            1: "Hard bop album",
            2: "Jazz album",
            3: "Funk album",
            4: "Another hard bop album",
            5: "Unknown genre",
        },
        genres={
            1: {10},
            2: {30},
            3: {40},
            4: {10},
        },
        instruments={},
        genre_parents={
            10: {20},
            20: {30},
        },
        instrument_parents={},
        genre_influences={
            10: {40},
        },
    )


def test_uses_verified_sparse_features(engine):
    expected, vocabulary = build_sparse_genre_features(
        engine.album_ids,
        engine.genres,
        engine.genre_parents,
        engine.genre_influences,
    )

    assert engine.genre_vocabulary == vocabulary

    np.testing.assert_allclose(
        engine.genre_matrix.toarray(),
        expected.toarray(),
        atol=1e-6,
    )


def test_multilevel_genre_explanation(engine):
    result = engine.explain_genres(1, 2)

    assert result["hierarchical_genre_overlap"] == [30]

    contribution = result["genre_contributions"][0]

    assert contribution["connection_type"] == "hierarchical"
    assert contribution["left_raw_weight"] == 0.25
    assert contribution["right_raw_weight"] == 1.0


def test_influence_explanation(engine):
    result = engine.explain_genres(1, 3)

    assert result["influence_genre_overlap"] == [40]

    contribution = result["genre_contributions"][0]

    assert contribution["connection_type"] == "influence"
    assert contribution["left_raw_weight"] == 0.25
    assert contribution["right_raw_weight"] == 1.0


def test_explanation_contributions_match_scores(engine):
    results = engine.recommend(1, limit=10)

    assert results

    for result in results:
        contributions = result["genre_contributions"]

        total = sum(
            item["cosine_contribution"]
            for item in contributions
        )

        assert total == pytest.approx(
            result["genre_similarity"],
            abs=1e-6,
        )


def test_missing_genres_produce_no_explanation(engine):
    result = engine.explain_genres(1, 5)

    assert result["genre_contributions"] == []
    assert result["hierarchical_genre_overlap"] == []
    assert result["influence_genre_overlap"] == []


def test_direct_genre_evidence_preserved(engine):
    result = engine.explain_genres(1, 4)

    direct = [
        item for item in result["genre_contributions"]
        if item["connection_type"] == "direct"
    ]

    assert len(direct) == 1
    assert direct[0]["genre_id"] == 10
    assert direct[0]["left_raw_weight"] == 1.0
    assert direct[0]["right_raw_weight"] == 1.0


def test_hierarchy_preferred_when_stronger():
    model = AlbumSimilarityEngine(
        albums={1: "A", 2: "B"},
        genres={1: {10}, 2: {20}},
        instruments={},
        genre_parents={10: {20}},
        instrument_parents={},
        genre_influences={10: {20}},
    )

    result = model.explain_genres(1, 2)

    assert result["hierarchical_genre_overlap"] == [20]
    assert result["influence_genre_overlap"] == []
