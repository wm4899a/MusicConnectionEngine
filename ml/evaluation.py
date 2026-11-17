import numpy as np


def compare_similarity_matrices(baseline_scores, hierarchical_scores):
    """Compare baseline and hierarchy-aware similarity matrices."""

    if baseline_scores.shape != hierarchical_scores.shape:
        raise ValueError("Similarity matrices must have matching dimensions.")

    if (
        baseline_scores.ndim != 2
        or baseline_scores.shape[0] != baseline_scores.shape[1]
    ):
        raise ValueError("Similarity matrices must be square.")

    upper_triangle = np.triu_indices(
        baseline_scores.shape[0], k=1
    )

    baseline = baseline_scores[upper_triangle]
    hierarchical = hierarchical_scores[upper_triangle]

    return {
        "total_pairs": len(baseline),
        "new_connections": int(
            np.sum(
                np.isclose(baseline, 0, atol=1e-9)
                & (hierarchical > 1e-9)
            )
        ),
        "increased_similarity": int(
            np.sum(hierarchical > baseline + 1e-9)
        ),
        "decreased_similarity": int(
            np.sum(hierarchical < baseline - 1e-9)
        ),
        "unchanged_similarity": int(
            np.sum(np.isclose(baseline, hierarchical, atol=1e-9))
        ),
        "mean_baseline_similarity": float(np.mean(baseline)),
        "mean_hierarchical_similarity": float(np.mean(hierarchical))
    }

def get_top_k_recommendations(
    similarity_scores,
    album_ids,
    target_album_id,
    k=5
):
    """Return the top K most similar albums, excluding the target."""

    if k < 1:
        raise ValueError("k must be at least 1.")

    album_ids = list(album_ids)

    if target_album_id not in album_ids:
        raise ValueError("Target album ID not found.")

    if similarity_scores.shape != (len(album_ids), len(album_ids)):
        raise ValueError("Similarity matrix dimensions do not match album IDs.")

    target_index = album_ids.index(target_album_id)

    recommendations = []

    for index, score in enumerate(similarity_scores[target_index]):
        if index == target_index:
            continue

        recommendations.append({
            "album_id": album_ids[index],
            "similarity": float(score)
        })

    recommendations.sort(
        key=lambda item: (-item["similarity"], item["album_id"])
    )

    return recommendations[:k]