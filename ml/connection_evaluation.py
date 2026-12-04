"""Evaluate sensitivity to connection dimension weights."""

import numpy as np

from ml.connection_scoring import (
    DIMENSIONS,
    DEFAULT_WEIGHTS,
    calculate_connection_scores,
)


def evaluation_scenarios():
    """Construct reproducible weighting experiments."""

    scenarios = {
        "baseline": dict(DEFAULT_WEIGHTS)
    }

    for dimension in DIMENSIONS:
        scenarios[f"only_{dimension}"] = {
            dimension: 1.0
        }

        scenarios[f"without_{dimension}"] = {
            name: weight
            for name, weight in DEFAULT_WEIGHTS.items()
            if name != dimension
        }

    scenarios["equal_weights"] = {
        name: 1.0 for name in DIMENSIONS
    }

    return scenarios


def evaluate_rankings(
    similarities,
    evidence,
    album_ids,
    reference_id,
    *,
    k=10,
):
    """Compare ranking behavior over a fixed evidence snapshot."""

    album_ids = np.asarray(album_ids)
    similarities = np.asarray(similarities)
    evidence = np.asarray(evidence)

    if album_ids.ndim != 1:
        raise ValueError("Album IDs must be one-dimensional")

    if len(set(album_ids)) != len(album_ids):
        raise ValueError("Duplicate album IDs")

    if reference_id not in album_ids:
        raise ValueError("Unknown reference album")

    expected = (len(album_ids), len(DIMENSIONS))

    if similarities.shape != expected:
        raise ValueError("Invalid similarity dimensions")

    if evidence.shape != expected:
        raise ValueError("Invalid evidence dimensions")

    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("Invalid recommendation limit")

    results = {}
    baseline_ids = None

    for name, weights in evaluation_scenarios().items():

        scores = calculate_connection_scores(
            similarities,
            evidence,
            weights=weights,
        )

        ranking = scores["ranking_score"]

        eligible = np.flatnonzero(
            (album_ids != reference_id)
            & (ranking > 0)
        )

        # Reproducible ordering with album-ID tie-breaking.
        order = np.lexsort((
            album_ids[eligible],
            -ranking[eligible],
        ))

        top = eligible[order[:k]]

        ids = album_ids[top].tolist()
        current = set(ids)

        if baseline_ids is None:
            baseline_ids = current

        shared = baseline_ids & current
        union = baseline_ids | current

        def mean(field):
            return (
                float(scores[field][top].mean())
                if len(top) else None
            )

        results[name] = {
            "recommended_album_ids": ids,
            "positive_candidates": len(eligible),
            "returned_candidates": len(top),
            "mean_ranking_score": mean("ranking_score"),
            "mean_observed_strength": mean("observed_strength"),
            "mean_evidence_coverage": mean("evidence_coverage"),
            "baseline_overlap": len(shared),
            "baseline_jaccard": (
                len(shared) / len(union)
                if union else None
            ),
        }

    return results
