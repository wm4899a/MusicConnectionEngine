import numpy as np
import pandas as pd
import pytest

from ml.genre_features import build_sparse_genre_features
from ml.feature_engineering import (
    build_combined_genre_matrix,
    apply_genre_specificity_weights,
)
from ml.similarity_model import prepare_sparse_features


def test_matches_original_mathematical_model():
    albums = [1, 2, 3, 4]

    genres = {
        1: {10},
        2: {20},
        3: {30, 40},
    }

    parents = {
        10: {20},
        20: {30},
    }

    influences = {
        10: {40},
    }

    actual, vocabulary = build_sparse_genre_features(
        albums,
        genres,
        parents,
        influences,
    )

    baseline = pd.DataFrame(
        {
            10: [1, 0, 0],
            20: [0, 1, 0],
            30: [0, 0, 1],
            40: [0, 0, 1],
        },
        index=[1, 2, 3],
    )

    relationships = pd.DataFrame({
        "subgenre": [10, 20],
        "parent_genre": [20, 30],
    })

    influence_rows = pd.DataFrame({
        "source_genre": [10],
        "influenced_by": [40],
    })

    combined = build_combined_genre_matrix(
        baseline,
        relationships,
        influence_rows,
    )

    weighted = apply_genre_specificity_weights(
        combined
    )

    expected = prepare_sparse_features(
        weighted.reindex(
            index=albums,
            columns=vocabulary,
            fill_value=0,
        )
    )

    np.testing.assert_allclose(
        actual.toarray(),
        expected.toarray(),
        atol=1e-6,
    )


def test_multilevel_hierarchy():
    matrix, vocabulary = build_sparse_genre_features(
        [1],
        {1: {10}},
        {10: {20}, 20: {30}},
        idf_strength=0,
    )

    vector = matrix.toarray()[0]

    direct = vector[vocabulary.index(10)]

    assert vector[vocabulary.index(20)] == pytest.approx(
        direct * 0.5
    )

    assert vector[vocabulary.index(30)] == pytest.approx(
        direct * 0.25
    )


def test_hierarchy_cycle_terminates():
    matrix, vocabulary = build_sparse_genre_features(
        [1],
        {1: {10}},
        {10: {20}, 20: {10}},
        idf_strength=0,
    )

    assert vocabulary == [10, 20]

    vector = matrix.toarray()[0]

    assert vector[1] == pytest.approx(vector[0] * 0.5)


def test_influences_do_not_propagate():
    matrix, vocabulary = build_sparse_genre_features(
        [1],
        {1: {10}},
        {20: {30}},
        {10: {20}, 20: {40}},
    )

    assert vocabulary == [10, 20]
    assert matrix.nnz == 2


def test_direct_features_override_inferred_features():
    matrix, vocabulary = build_sparse_genre_features(
        [1],
        {1: {10, 20}},
        {10: {20}},
        idf_strength=0,
    )

    assert matrix[0, vocabulary.index(10)] == pytest.approx(
        matrix[0, vocabulary.index(20)]
    )


def test_missing_album_genres():
    matrix, _ = build_sparse_genre_features(
        [1, 2],
        {1: {10}},
        {},
    )

    assert matrix.shape == (2, 1)
    assert matrix[0, 0] == pytest.approx(1.0)
    assert matrix[1, 0] == 0


def test_empty_catalog():
    matrix, vocabulary = build_sparse_genre_features(
        [],
        {},
        {},
    )

    assert matrix.shape == (0, 0)
    assert vocabulary == []


def test_no_genre_evidence():
    matrix, vocabulary = build_sparse_genre_features(
        [1, 2],
        {},
        {},
    )

    assert matrix.shape == (2, 0)
    assert vocabulary == []


def test_cosine_similarity_is_symmetric():
    matrix, _ = build_sparse_genre_features(
        [1, 2],
        {1: {10}, 2: {20}},
        {10: {20}},
    )

    scores = (matrix @ matrix.T).toarray()

    np.testing.assert_allclose(scores, scores.T)
    np.testing.assert_allclose(
        np.diag(scores), [1, 1], atol=1e-6
    )

    assert 0 < scores[0, 1] < 1


@pytest.mark.parametrize(
    "parameters",
    [
        {"parent_weight": 0},
        {"parent_weight": 1.5},
        {"influence_weight": -0.5},
        {"idf_strength": 2},
    ],
)
def test_invalid_parameters(parameters):
    with pytest.raises(ValueError):
        build_sparse_genre_features(
            [1], {1: {10}}, {}, **parameters
        )
