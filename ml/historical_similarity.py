"""Evidence-aware historical similarity between artists."""

import numpy as np


def calculate_historical_similarity(
    features,
    artist_a,
    artist_b,
):
    """Measure shared historical evidence without normalization inflation."""

    artist_index = features["artist_index"]

    if (
        artist_a not in artist_index
        or artist_b not in artist_index
    ):
        return None

    index_a = artist_index[artist_a]
    index_b = artist_index[artist_b]

    available = features["available"]

    if not available[index_a] or not available[index_b]:
        return None

    matrix = features["matrix"]

    row_a = matrix.getrow(index_a)
    row_b = matrix.getrow(index_b)

    shared = row_a.multiply(row_b)

    numerator = float(shared.sum())

    denominator = float(
        row_a.maximum(row_b).sum()
    )

    if denominator <= 0:
        return None

    return float(
        np.clip(numerator / denominator, 0.0, 1.0)
    )


def get_historical_recommendations(
    features,
    artist_id,
    top_n=10,
    min_score=0.0,
):
    """Retrieve the highest-scoring historical connections."""

    if top_n < 1:
        raise ValueError("top_n must be positive.")

    if not 0 <= min_score <= 1:
        raise ValueError("min_score must be between 0 and 1.")

    artist_index = features["artist_index"]

    if artist_id not in artist_index:
        return []

    source_index = artist_index[artist_id]

    if not features["available"][source_index]:
        return []

    matrix = features["matrix"]
    source = matrix.getrow(source_index)

    # Identify candidates sharing historical features.
    overlap = (matrix @ source.T).tocoo()

    recommendations = []

    for candidate_index in overlap.row:

        if candidate_index == source_index:
            continue

        candidate_id = features["artist_ids"][
            candidate_index
        ]

        score = calculate_historical_similarity(
            features,
            artist_id,
            candidate_id,
        )

        if score is None or score <= 0:
            continue

        if score < min_score:
            continue

        recommendations.append({
            "artist_id": candidate_id,
            "historical_similarity": score,
        })

    recommendations.sort(
        key=lambda record: (
            -record["historical_similarity"],
            record["artist_id"],
        )
    )

    return recommendations[:top_n]


def explain_historical_similarity(
    features,
    artist_a,
    artist_b,
):
    """Explain individual context contributions to historical similarity."""

    score = calculate_historical_similarity(
        features,
        artist_a,
        artist_b,
    )

    if score is None:
        return {
            "available": False,
            "historical_similarity": None,
            "shared_contexts": [],
            "causal_influence_established": False,
        }

    artist_index = features["artist_index"]
    matrix = features["matrix"]

    row_a = matrix.getrow(artist_index[artist_a])
    row_b = matrix.getrow(artist_index[artist_b])

    denominator = float(
        row_a.maximum(row_b).sum()
    )

    weights_a = dict(zip(row_a.indices, row_a.data))
    weights_b = dict(zip(row_b.indices, row_b.data))

    shared_contexts = []

    for column in weights_a.keys() & weights_b.keys():

        context_id = features["context_ids"][column]

        weight_a = float(weights_a[column])
        weight_b = float(weights_b[column])

        contribution = (
            weight_a * weight_b / denominator
        )

        shared_contexts.append({
            "context_entity_id": context_id,
            "context_label": features[
                "context_labels"
            ][context_id],
            "artist_a_weight": weight_a,
            "artist_b_weight": weight_b,
            "similarity_contribution": contribution,
        })

    shared_contexts.sort(
        key=lambda record: (
            -record["similarity_contribution"],
            record["context_entity_id"],
        )
    )

    return {
        "available": True,
        "historical_similarity": score,
        "shared_contexts": shared_contexts,
        "shared_context_count": len(shared_contexts),
        "causal_influence_established": False,
    }
