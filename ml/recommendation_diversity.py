"""Evaluate recommendation diversity and evidence-ranking policies."""

from collections import Counter

import numpy as np

from ml.connection_scoring import calculate_connection_scores

from ml.evidence_ranking import (
    PENALTY_EXPONENTS,
    rank_with_penalty,
)


def geographical_metrics(album_ids, album_countries):
    """Measure diversity using fractional geographical attribution."""

    distribution = Counter()
    known = 0

    for album_id in album_ids:
        countries = album_countries.get(album_id, ())
        countries = {country for country in countries if country}

        if not countries:
            continue

        known += 1

        for country in countries:
            distribution[country] += 1 / len(countries)

    total = len(album_ids)

    return {
        "recommendations": total,
        "known_geography": known,
        "geographical_coverage": (
            known / total if total else None
        ),
        "unique_countries": len(distribution),
        "us_share": (
            distribution["US"] / known
            if known else None
        ),
        "geographical_hhi": (
            sum(
                (count / known) ** 2
                for count in distribution.values()
            )
            if known else None
        ),
        "country_distribution": dict(distribution),
    }


def evaluate_evidence_penalties(
    similarities,
    evidence,
    album_ids,
    reference_id,
    album_countries,
    *,
    weights=None,
    k=10,
):
    """Compare penalty policies using the same underlying evidence."""

    album_ids = np.asarray(album_ids)

    if album_ids.ndim != 1:
        raise ValueError("Invalid album IDs")

    if len(set(album_ids)) != len(album_ids):
        raise ValueError("Duplicate album IDs")

    if reference_id not in album_ids:
        raise ValueError("Unknown reference album")

    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("Invalid recommendation limit")

    result = calculate_connection_scores(
        similarities,
        evidence,
        weights=weights,
    )

    # Correct numerical rounding at probability boundaries.
    strength = np.clip(
        result["observed_strength"], 0, 1
    )

    coverage = np.clip(
        result["evidence_coverage"], 0, 1
    )

    if strength.shape != album_ids.shape:
        raise ValueError("Album and evidence dimensions differ")

    def select(alpha):
        scores = rank_with_penalty(
            strength, coverage, alpha
        )

        eligible = np.flatnonzero(
            (album_ids != reference_id)
            & (scores > 0)
        )

        order = np.lexsort((
            album_ids[eligible],
            -scores[eligible],
        ))

        return eligible[order[:k]]

    baseline = set(album_ids[select(1.0)])
    experiments = {}

    for alpha in PENALTY_EXPONENTS:
        indices = select(alpha)
        ids = album_ids[indices].tolist()

        current = set(ids)
        union = baseline | current

        experiments[alpha] = {
            "recommended_album_ids": ids,
            "mean_observed_strength": (
                float(strength[indices].mean())
                if len(indices) else None
            ),
            "mean_evidence_coverage": (
                float(coverage[indices].mean())
                if len(indices) else None
            ),
            "baseline_overlap": len(baseline & current),
            "baseline_jaccard": (
                len(baseline & current) / len(union)
                if union else None
            ),
            **geographical_metrics(ids, album_countries),
        }

    return experiments
