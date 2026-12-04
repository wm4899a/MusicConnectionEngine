import numpy as np
import pytest

from ml.lyrical_similarity import LyricalSimilarityIndex
from ml.album_semantic_features import AlbumSemanticModel


def sample_model():

    index = LyricalSimilarityIndex(
        [1, 2, 3, 4, 5, 6],
        [
            [1, 0],
            [1, 0],
            [1, 0],
            [-1, 0],
            [-1, 0],
            [-1, 0],
        ],
    )

    return AlbumSemanticModel(
        index,
        [10, 20, 30, 40, 50],
        {
            10: [1, 2, 3],
            20: [4, 5, 6],
            30: [1, 2, 3, 7, 8, 9],
            40: [1, 2],
            50: [7, 8, 9],
        },
    )


def test_album_eligibility():
    model = sample_model()

    assert model.eligible_albums == {10, 20, 30}


def test_identical_semantic_profiles():
    model = sample_model()

    result = model.compare(10, 30)

    assert result["similarity"] == pytest.approx(1)


def test_opposing_semantic_profiles():
    model = sample_model()

    result = model.compare(10, 20)

    assert result["centered_cosine"] == pytest.approx(-1)
    assert result["similarity"] == 0
    assert result["evidence_coverage"] == 1


def test_partial_recording_coverage():
    model = sample_model()

    result = model.compare(10, 30)

    assert result["evidence_coverage"] == pytest.approx(0.5)


def test_insufficient_recordings():
    model = sample_model()

    assert model.compare(10, 40) is None


def test_missing_recordings():
    model = sample_model()

    assert model.compare(10, 50) is None


def test_catalog_scores_match_comparison():
    model = sample_model()

    scores = model.scores(10)

    for aid in model.eligible_albums:
        index = model.positions[aid]
        pair = model.compare(10, aid)

        assert scores["similarity"][index] == pytest.approx(
            pair["similarity"]
        )

        assert scores["coverage"][index] == pytest.approx(
            pair["evidence_coverage"]
        )


def test_missingness_preserved():
    model = sample_model()

    scores = model.scores(10)

    assert np.isnan(scores["similarity"][3:]).all()
    assert (scores["coverage"][3:] == 0).all()


def test_unsupported_reference():
    model = sample_model()

    scores = model.scores(50)

    assert np.isnan(scores["similarity"]).all()
    assert (scores["coverage"] == 0).all()


def test_duplicate_recordings_not_counted_twice():

    index = LyricalSimilarityIndex(
        [1, 2],
        [[1, 0], [-1, 0]],
    )

    model = AlbumSemanticModel(
        index,
        [10],
        {10: [1, 1, 1, 2]},
    )

    assert model.profiles[10]["total_recordings"] == 2
    assert 10 not in model.eligible_albums


def test_degenerate_centered_embeddings():

    index = LyricalSimilarityIndex(
        [1, 2, 3],
        [[1, 0], [1, 0], [1, 0]],
    )

    model = AlbumSemanticModel(
        index,
        [10],
        {10: [1, 2, 3]},
    )

    assert not model.eligible_albums
    assert model.profiles[10]["usable_recordings"] == 0


def test_unknown_album():
    model = sample_model()

    with pytest.raises(ValueError):
        model.scores(999)


def test_comparison_symmetry():
    model = sample_model()

    forward = model.compare(10, 30)
    reverse = model.compare(30, 10)

    assert forward["similarity"] == reverse["similarity"]
    assert forward["evidence_coverage"] == reverse["evidence_coverage"]
