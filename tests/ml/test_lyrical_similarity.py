import numpy as np
import pytest

from ml.lyrical_similarity import LyricalSimilarityIndex


@pytest.fixture
def index():

    return LyricalSimilarityIndex(
        [1, 2, 3, 4],
        [
            [1, 0],
            [0.8, 0.6],
            [0, 1],
            [-1, 0],
        ],
    )


def test_identical_similarity(index):

    assert index.compare(1, 1) == pytest.approx(1)


def test_orthogonal_similarity(index):

    assert index.compare(1, 3) == pytest.approx(0)


def test_opposite_similarity(index):

    assert index.compare(1, 4) == pytest.approx(-1)


def test_similarity_symmetry(index):

    assert index.compare(1, 2) == pytest.approx(
        index.compare(2, 1)
    )


def test_recommendation_order(index):

    rows = index.recommend(1, top_n=3)

    assert [r["recording_id"] for r in rows] == [2, 3, 4]


def test_self_excluded(index):

    rows = index.recommend(1)

    assert all(r["recording_id"] != 1 for r in rows)


def test_unknown_recording(index):

    with pytest.raises(KeyError):
        index.recommend(999)


def test_duplicate_recordings():

    with pytest.raises(ValueError):
        LyricalSimilarityIndex([1, 1], [[1, 0], [0, 1]])


def test_invalid_normalization():

    with pytest.raises(ValueError):
        LyricalSimilarityIndex([1], [[2, 0]])


def test_nonfinite_embeddings():

    with pytest.raises(ValueError):
        LyricalSimilarityIndex([1], [[np.nan, 0]])


def test_invalid_limit(index):

    with pytest.raises(ValueError):
        index.recommend(1, top_n=0)
