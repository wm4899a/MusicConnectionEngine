"""Sparse historical features for artist similarity."""

import numpy as np
from scipy.sparse import csr_matrix

from data_pipeline.historical.evidence import (
    calculate_historical_evidence_weight,
)


def build_historical_feature_matrix(
    artist_ids,
    connections,
):
    """Construct weighted artist-context features."""

    artist_ids = sorted(set(artist_ids))

    artist_index = {
        artist_id: index
        for index, artist_id in enumerate(artist_ids)
    }

    feature_weights = {}
    context_labels = {}

    for connection in connections:

        artist_id = connection["artist_id"]
        context_id = connection["context_entity_id"]

        if artist_id not in artist_index:
            continue

        weight = calculate_historical_evidence_weight(
            connection
        )

        if weight <= 0:
            continue

        key = (artist_id, context_id)

        feature_weights[key] = max(
            feature_weights.get(key, 0.0),
            weight,
        )

        context_labels[context_id] = (
            connection["context_label"]
        )

    context_ids = sorted(context_labels)

    context_index = {
        context_id: index
        for index, context_id in enumerate(context_ids)
    }

    rows = []
    columns = []
    values = []

    for (artist_id, context_id), weight in (
        feature_weights.items()
    ):

        rows.append(artist_index[artist_id])
        columns.append(context_index[context_id])
        values.append(weight)

    matrix = csr_matrix(
        (values, (rows, columns)),
        shape=(len(artist_ids), len(context_ids)),
        dtype=np.float64,
    )

    matrix.sort_indices()

    available = np.diff(matrix.indptr) > 0

    return {
        "matrix": matrix,
        "artist_ids": artist_ids,
        "artist_index": artist_index,
        "context_ids": context_ids,
        "context_index": context_index,
        "context_labels": context_labels,
        "available": available,
    }

def apply_historical_specificity_weights(
    features,
    strength=1.0,
):
    """Reduce the influence of widely shared historical contexts."""

    if not 0 <= strength <= 1:
        raise ValueError(
            "strength must be between 0 and 1."
        )

    matrix = features["matrix"]

    represented_artists = int(
        features["available"].sum()
    )

    frequencies = np.asarray(
        matrix.getnnz(axis=0)
    ).ravel()

    specificity = (
        np.log(
            (represented_artists + 1)
            / (frequencies + 1)
        ) + 1
    )

    if specificity.size:
        specificity /= specificity.max()

    weights = specificity ** strength

    weighted_matrix = matrix.multiply(
        weights
    ).tocsr()

    weighted_matrix.sort_indices()

    return {
        **features,
        "matrix": weighted_matrix,
        "context_specificity": {
            context_id: float(weight)
            for context_id, weight in zip(
                features["context_ids"],
                weights,
            )
        },
        "specificity_strength": strength,
    }
