import numpy as np
from ml.similarity_model import iter_similarity_batches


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

def compare_similarity_batches(
    baseline_features,
    enriched_features,
    batch_size=256,
    tolerance=1e-6,
):
    """Compare similarity models without storing full score matrices."""

    if baseline_features.shape[0] != enriched_features.shape[0]:
        raise ValueError("Models must contain the same albums.")

    stats = {
        "total_pairs": 0,
        "new_connections": 0,
        "increased_similarity": 0,
        "decreased_similarity": 0,
        "unchanged_similarity": 0,
    }

    baseline_sum = 0.0
    enriched_sum = 0.0

    baseline_batches = iter_similarity_batches(
        baseline_features, batch_size
    )

    enriched_batches = iter_similarity_batches(
        enriched_features, batch_size
    )

    for baseline_batch, enriched_batch in zip(
        baseline_batches, enriched_batches
    ):
        start, end, baseline_scores = baseline_batch
        _, _, enriched_scores = enriched_batch

        for local_index, global_index in enumerate(range(start, end)):
            baseline = baseline_scores[
                local_index, global_index + 1:
            ]

            enriched = enriched_scores[
                local_index, global_index + 1:
            ]

            difference = enriched - baseline

            stats["total_pairs"] += baseline.size

            stats["new_connections"] += int(np.sum(
                (baseline <= tolerance)
                & (enriched > tolerance)
            ))

            stats["increased_similarity"] += int(np.sum(
                difference > tolerance
            ))

            stats["decreased_similarity"] += int(np.sum(
                difference < -tolerance
            ))

            stats["unchanged_similarity"] += int(np.sum(
                np.abs(difference) <= tolerance
            ))

            baseline_sum += baseline.sum(dtype=np.float64)
            enriched_sum += enriched.sum(dtype=np.float64)

    total = stats["total_pairs"]

    stats["mean_baseline_similarity"] = (
        float(baseline_sum / total) if total else 0.0
    )

    stats["mean_enriched_similarity"] = (
        float(enriched_sum / total) if total else 0.0
    )

    return stats
