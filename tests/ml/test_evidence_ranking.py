import numpy as np
import pytest

from ml.evidence_ranking import (
    PENALTY_EXPONENTS,
    rank_with_penalty,
)

from ml.connection_scoring import (
    DIMENSIONS,
    calculate_connection_scores,
)


def test_original_policy():
    strength = [0.9, 0.6]
    coverage = [0.3, 0.8]

    np.testing.assert_allclose(
        rank_with_penalty(strength, coverage, 1),
        [0.27, 0.48],
    )


def test_matches_unified_engine():
    rng = np.random.default_rng(42)

    shape = (100, len(DIMENSIONS))

    similarities = rng.random(shape)
    evidence = rng.random(shape)

    result = calculate_connection_scores(
        similarities, evidence
    )

    experimental = rank_with_penalty(
        result["observed_strength"],
        result["evidence_coverage"],
        alpha=1,
    )

    np.testing.assert_allclose(
        experimental,
        result["ranking_score"],
    )


def test_no_penalty():
    np.testing.assert_allclose(
        rank_with_penalty(
            [0.9, 0.6], [0.3, 0.8], 0
        ),
        [0.9, 0.6],
    )


@pytest.mark.parametrize("alpha", PENALTY_EXPONENTS)
def test_missing_evidence_never_ranked(alpha):
    scores = rank_with_penalty(
        [np.nan, 0.8],
        [0, 0.5],
        alpha,
    )

    assert scores[0] == 0
    assert scores[1] > 0


@pytest.mark.parametrize("alpha", PENALTY_EXPONENTS)
def test_complete_evidence_unchanged(alpha):
    np.testing.assert_allclose(
        rank_with_penalty([0.8], [1], alpha),
        [0.8],
    )


def test_penalty_monotonicity():
    scores = [
        rank_with_penalty([0.8], [0.5], alpha)[0]
        for alpha in PENALTY_EXPONENTS
    ]

    assert np.all(np.diff(scores) <= 0)


@pytest.mark.parametrize("alpha", [-1, np.nan, np.inf])
def test_invalid_exponent(alpha):
    with pytest.raises(ValueError):
        rank_with_penalty([0.8], [0.5], alpha)


@pytest.mark.parametrize("coverage", [-0.1, 1.1, np.nan])
def test_invalid_coverage(coverage):
    with pytest.raises(ValueError):
        rank_with_penalty([0.8], [coverage])


def test_missing_strength_with_evidence():
    with pytest.raises(ValueError):
        rank_with_penalty([np.nan], [0.5])


def test_shape_mismatch():
    with pytest.raises(ValueError):
        rank_with_penalty([0.8, 0.9], [0.5])
