import numpy as np
from ml.evaluation import (
    compare_similarity_matrices,
    get_top_k_recommendations
)


def test_similarity_evaluation_counts():
    baseline = np.array([
        [1.0, 0.0, 0.5],
        [0.0, 1.0, 0.0],
        [0.5, 0.0, 1.0]
    ])

    hierarchical = np.array([
        [1.0, 0.2, 0.5],
        [0.2, 1.0, 0.0],
        [0.5, 0.0, 1.0]
    ])

    results = compare_similarity_matrices(
        baseline,
        hierarchical
    )

    assert results["total_pairs"] == 3
    assert results["new_connections"] == 1
    assert results["increased_similarity"] == 1
    assert results["decreased_similarity"] == 0
    assert results["unchanged_similarity"] == 2

def test_top_k_recommendations():
    album_ids = [10, 20, 30, 40]

    similarity_scores = np.array([
        [1.0, 0.8, 0.3, 0.6],
        [0.8, 1.0, 0.4, 0.5],
        [0.3, 0.4, 1.0, 0.2],
        [0.6, 0.5, 0.2, 1.0]
    ])

    recommendations = get_top_k_recommendations(
        similarity_scores,
        album_ids,
        target_album_id=10,
        k=2
    )

    assert len(recommendations) == 2
    assert recommendations[0]["album_id"] == 20
    assert recommendations[0]["similarity"] == 0.8
    assert recommendations[1]["album_id"] == 40
    assert recommendations[1]["similarity"] == 0.6

def test_sparse_similarity_matches_dense_similarity():
    import numpy as np
    import pandas as pd
    from scipy.sparse import issparse
    from sklearn.metrics.pairwise import cosine_similarity
    from ml.similarity_model import prepare_sparse_features

    matrix = pd.DataFrame({
        "jazz": [1.0, 0.5, 0.0],
        "bebop": [0.5, 1.0, 0.0],
        "rock": [0.0, 0.0, 1.0],
    })

    sparse = prepare_sparse_features(matrix)

    assert issparse(sparse)
    assert sparse.dtype == np.float32
    assert sparse.nnz == 5

    dense_scores = cosine_similarity(matrix)
    sparse_scores = (sparse @ sparse.T).toarray()

    np.testing.assert_allclose(
        dense_scores,
        sparse_scores,
        atol=1e-6,
    )

def test_batched_similarity_matches_full_matrix():
    import numpy as np
    import pandas as pd
    from sklearn.metrics.pairwise import cosine_similarity

    from ml.similarity_model import (
        prepare_sparse_features,
        iter_similarity_batches,
    )

    matrix = pd.DataFrame({
        "jazz": [1.0, 0.5, 0.0, 0.25, 0.0],
        "bebop": [0.5, 1.0, 0.0, 1.0, 0.0],
        "rock": [0.0, 0.0, 1.0, 0.0, 1.0],
    })

    features = prepare_sparse_features(matrix)

    batches = list(
        iter_similarity_batches(features, batch_size=2)
    )

    assert [(start, end) for start, end, _ in batches] == [
        (0, 2),
        (2, 4),
        (4, 5),
    ]

    batched_scores = np.vstack([
        scores for _, _, scores in batches
    ])

    expected_scores = cosine_similarity(matrix)

    np.testing.assert_allclose(
        batched_scores,
        expected_scores,
        atol=1e-6,
    )

def test_streaming_evaluation_matches_dense_evaluation():
    import numpy as np
    import pandas as pd
    from sklearn.metrics.pairwise import cosine_similarity

    from ml.similarity_model import prepare_sparse_features
    from ml.evaluation import (
        compare_similarity_matrices,
        compare_similarity_batches,
    )

    baseline = pd.DataFrame({
        "jazz": [1, 0, 0],
        "bebop": [0, 1, 0],
        "rock": [0, 0, 1],
    })

    enriched = pd.DataFrame({
        "jazz": [1.0, 0.5, 0.0],
        "bebop": [0.0, 1.0, 0.0],
        "rock": [0.0, 0.0, 1.0],
    })

    expected = compare_similarity_matrices(
        cosine_similarity(baseline),
        cosine_similarity(enriched),
    )

    actual = compare_similarity_batches(
        prepare_sparse_features(baseline),
        prepare_sparse_features(enriched),
        batch_size=2,
    )

    for key in [
        "total_pairs",
        "new_connections",
        "increased_similarity",
        "decreased_similarity",
        "unchanged_similarity",
    ]:
        assert actual[key] == expected[key]

    assert actual["total_pairs"] == 3
    assert actual["new_connections"] == 1

    np.testing.assert_allclose(
        actual["mean_baseline_similarity"],
        expected["mean_baseline_similarity"],
        atol=1e-6,
    )

    np.testing.assert_allclose(
        actual["mean_enriched_similarity"],
        expected["mean_hierarchical_similarity"],
        atol=1e-6,
    )

def test_sparse_recommendation_ranking():
    import pandas as pd

    from ml.similarity_model import (
        prepare_sparse_features,
        get_sparse_top_k_recommendations,
    )

    matrix = pd.DataFrame({
        "jazz": [1, 1, 1, 0],
        "bebop": [1, 1, 0, 0],
        "rock": [0, 0, 0, 1],
    }, index=[21, 175, 300, 400])

    features = prepare_sparse_features(matrix)

    recommendations = get_sparse_top_k_recommendations(
        features,
        matrix.index,
        target_album_id=21,
        k=5,
    )

    assert len(recommendations) == 2
    assert recommendations[0]["album_id"] == 175
    assert recommendations[1]["album_id"] == 300
    assert recommendations[0]["similarity"] > (
        recommendations[1]["similarity"]
    )


def test_sparse_recommendation_missing_album():
    import pandas as pd

    from ml.similarity_model import (
        prepare_sparse_features,
        get_sparse_top_k_recommendations,
    )

    matrix = pd.DataFrame({
        "jazz": [1, 1],
    }, index=[21, 175])

    features = prepare_sparse_features(matrix)

    assert get_sparse_top_k_recommendations(
        features,
        matrix.index,
        target_album_id=999,
    ) is None


def test_sparse_recommendation_deterministic_ties():
    import pandas as pd

    from ml.similarity_model import (
        prepare_sparse_features,
        get_sparse_top_k_recommendations,
    )

    matrix = pd.DataFrame({
        "jazz": [1, 1, 1],
    }, index=[21, 300, 175])

    features = prepare_sparse_features(matrix)

    recommendations = get_sparse_top_k_recommendations(
        features,
        matrix.index,
        target_album_id=21,
        k=1,
    )

    assert len(recommendations) == 1
    assert recommendations[0]["album_id"] == 175
