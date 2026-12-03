import numpy as np
import pytest
from scipy.sparse import csr_matrix

from ml.album_historical_features import AlbumHistoricalEvidence
from ml.historical_similarity import get_historical_recommendations


@pytest.fixture
def engine():
    matrix = csr_matrix([
        [0.8, 0.0],
        [0.4, 0.0],
        [0.6, 0.5],
        [0.0, 0.7],
        [0.0, 0.0],
    ])

    model = {
        "artists": {
            10: "Artist A",
            20: "Artist B",
            30: "Artist C",
            40: "Artist D",
            50: "Artist E",
        },
        "features": {
            "matrix": matrix,
            "artist_ids": [10, 20, 30, 40, 50],
            "artist_index": {
                10: 0, 20: 1, 30: 2, 40: 3, 50: 4
            },
            "context_ids": [100, 200],
            "context_index": {100: 0, 200: 1},
            "context_labels": {
                100: "Historical context A",
                200: "Historical context B",
            },
            "available": np.array([
                True, True, True, True, False
            ]),
            "context_specificity": {
                100: 1.0, 200: 1.0
            },
            "specificity_strength": 1.0,
        },
        "evidence_index": {
            (10, 100): [{"source": "Evidence A"}],
            (20, 100): [{"source": "Evidence B"}],
            (30, 100): [{"source": "Evidence C"}],
        },
    }

    return AlbumHistoricalEvidence(
        album_ids=[1, 2, 3, 4, 5, 6, 7],
        album_artists={
            1: {10, 20},
            2: {30},
            3: {40},
            4: {50},
            6: {10},
            7: {20},
        },
        historical_model=model,
    )


def test_strongest_evidence_retained(engine):
    row = engine.matrix.getrow(engine.indices[1])

    np.testing.assert_allclose(
        row.toarray().ravel(),
        [0.8, 0.0],
    )


def test_no_inflation_from_multiple_artists(engine):
    np.testing.assert_allclose(
        engine.matrix.getrow(engine.indices[1]).toarray(),
        engine.matrix.getrow(engine.indices[6]).toarray(),
    )


def test_historical_similarity(engine):
    result = engine.compare(1, 2)

    expected = (0.8 * 0.6) / (0.8 + 0.5)

    assert result["similarity"] == pytest.approx(expected)


def test_weak_evidence_remains_weak(engine):
    result = engine.compare(7, 7)

    assert result["similarity"] == pytest.approx(0.4)


def test_disjoint_contexts(engine):
    result = engine.compare(1, 3)

    assert result["available"]
    assert result["similarity"] == 0
    assert result["shared_contexts"] == []


@pytest.mark.parametrize("album_id", [4, 5])
def test_missing_historical_evidence(engine, album_id):
    result = engine.compare(1, album_id)

    assert result["similarity"] is None
    assert not result["available"]


def test_artist_provenance_preserved(engine):
    result = engine.compare(1, 2)

    context = result["shared_contexts"][0]

    assert context["context_entity_id"] == 100

    assert [
        artist["artist_id"]
        for artist in context["left_supporting_artists"]
    ] == [10, 20]

    assert context["left_supporting_artists"][0][
        "evidence"
    ] == [{"source": "Evidence A"}]


def test_no_causal_inference(engine):
    result = engine.compare(1, 2)

    assert result["album_participation_established"] is False
    assert result["causal_influence_established"] is False


def test_explanations_reconstruct_score(engine):
    result = engine.compare(1, 2)

    assert sum(
        context["similarity_contribution"]
        for context in result["shared_contexts"]
    ) == pytest.approx(result["similarity"])


def test_symmetric_scores(engine):
    scores = np.stack([
        engine.scores(album_id)
        for album_id in engine.album_ids
    ])

    np.testing.assert_allclose(
        scores,
        scores.T,
        equal_nan=True,
    )

    finite = scores[np.isfinite(scores)]

    assert (finite >= 0).all()
    assert (finite <= 1).all()


def test_vectorized_pairwise_equivalence(engine):
    for left_id in engine.album_ids:
        scores = engine.scores(left_id)

        for position, right_id in enumerate(engine.album_ids):
            expected = engine.compare(
                left_id, right_id
            )["similarity"]

            if expected is None:
                assert np.isnan(scores[position])
            else:
                assert scores[position] == pytest.approx(expected)


def test_existing_artist_model_equivalence(engine):
    recommendations = get_historical_recommendations(
        engine.features,
        10,
        top_n=4,
        min_score=0.0,
    )

    expected = next(
        row["historical_similarity"]
        for row in recommendations
        if row["artist_id"] == 30
    )

    # Album 6 belongs only to artist 10.
    # Album 2 belongs only to artist 30.
    assert engine.compare(6, 2)[
        "similarity"
    ] == pytest.approx(expected)
