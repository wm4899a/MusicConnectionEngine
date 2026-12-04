"""Unified, configurable, evidence-aware connection scoring."""

import numpy as np


DIMENSIONS = (
    "genre",
    "instrument",
    "audio",
    "personnel",
    "works",
    "geography",
    "history",
)

DEFAULT_WEIGHTS = {
    "genre": 0.30,
    "instrument": 0.15,
    "audio": 0.25,
    "personnel": 0.10,
    "works": 0.10,
    "geography": 0.05,
    "history": 0.05,
}


def normalize_weights(weights=None):
    """Normalize nonnegative dimension weights to sum to one.

    Explicit weight mappings disable omitted dimensions.
    """

    if weights is None:
        weights = DEFAULT_WEIGHTS

    unknown = set(weights) - set(DIMENSIONS)

    if unknown:
        raise ValueError(
            f"Unknown connection dimensions: {sorted(unknown)}"
        )

    values = np.array([
        weights.get(dimension, 0.0)
        for dimension in DIMENSIONS
    ], dtype=np.float64)

    if not np.isfinite(values).all():
        raise ValueError("Weights must be finite")

    if (values < 0).any():
        raise ValueError("Weights must be nonnegative")

    maximum = values.max()

    if maximum <= 0:
        raise ValueError("At least one weight must be positive")

    # Scale first to avoid overflow with large weights.
    values = values / maximum

    return values / values.sum()


def calculate_connection_scores(
    similarities,
    evidence,
    weights=None,
):
    """Calculate unified scores for one or many comparisons.

    The final array axis follows DIMENSIONS.

    Missing similarities must have zero evidence coverage.
    """

    similarities = np.asarray(
        similarities, dtype=np.float64
    )

    evidence = np.asarray(
        evidence, dtype=np.float64
    )

    if similarities.shape != evidence.shape:
        raise ValueError(
            "Similarity and evidence shapes must match"
        )

    if (
        similarities.ndim == 0
        or similarities.shape[-1] != len(DIMENSIONS)
    ):
        raise ValueError(
            "Expected seven connection dimensions"
        )

    if not np.isfinite(evidence).all():
        raise ValueError("Evidence must be finite")

    if ((evidence < 0) | (evidence > 1)).any():
        raise ValueError(
            "Evidence must be between zero and one"
        )

    if np.isinf(similarities).any():
        raise ValueError("Infinite similarities are invalid")

    missing = np.isnan(similarities)

    if (missing & (evidence > 0)).any():
        raise ValueError(
            "Missing similarities require zero evidence"
        )

    finite = similarities[~missing]

    if ((finite < 0) | (finite > 1)).any():
        raise ValueError(
            "Similarities must be between zero and one"
        )

    normalized_weights = normalize_weights(weights)

    weighted_evidence = (
        evidence * normalized_weights
    )

    contributions = (
        np.nan_to_num(similarities, nan=0.0)
        * weighted_evidence
    )

    coverage = weighted_evidence.sum(axis=-1)

    ranking_score = contributions.sum(axis=-1)

    observed_strength = np.divide(
        ranking_score,
        coverage,
        out=np.full_like(
            ranking_score,
            np.nan,
            dtype=np.float64,
        ),
        where=coverage > 0,
    )

    return {
        "observed_strength": observed_strength,
        "evidence_coverage": coverage,
        "ranking_score": ranking_score,
        "dimension_contributions": contributions,
        "normalized_weights": normalized_weights,
        "weighted_evidence": weighted_evidence,
    }
