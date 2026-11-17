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