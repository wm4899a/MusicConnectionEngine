"""Experimental evidence-coverage ranking policies."""

import numpy as np


PENALTY_EXPONENTS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)


def rank_with_penalty(strength, coverage, alpha=1.0):
    """Apply a configurable evidence penalty.

    alpha=1 reproduces the existing ranking policy.
    alpha=0 ranks by observed strength alone.
    Zero-evidence candidates always receive zero.
    """

    strength = np.asarray(strength, dtype=np.float64)
    coverage = np.asarray(coverage, dtype=np.float64)

    if strength.shape != coverage.shape:
        raise ValueError("Strength and coverage shapes must match")

    if not np.isfinite(alpha) or alpha < 0:
        raise ValueError("Invalid penalty exponent")

    if not np.isfinite(coverage).all():
        raise ValueError("Coverage must be finite")

    if ((coverage < 0) | (coverage > 1)).any():
        raise ValueError("Coverage outside valid range")

    if np.isinf(strength).any():
        raise ValueError("Infinite strength")

    available = coverage > 0

    if not np.isfinite(strength[available]).all():
        raise ValueError("Available evidence requires finite strength")

    finite = strength[np.isfinite(strength)]

    if ((finite < 0) | (finite > 1)).any():
        raise ValueError("Strength outside valid range")

    scores = np.zeros_like(coverage)

    scores[available] = (
        strength[available]
        * coverage[available] ** alpha
    )

    return scores
