import numpy as np
import pytest

from ml.connection_scoring import (
    DIMENSIONS,
    DEFAULT_WEIGHTS,
    normalize_weights,
    calculate_connection_scores,
)


def test_default_weights():
    weights = normalize_weights()

    assert weights.sum() == pytest.approx(1)

    np.testing.assert_allclose(
        weights,
        [DEFAULT_WEIGHTS[d] for d in DIMENSIONS],
    )


def test_custom_weights():
    weights = normalize_weights({
        "genre": 3,
        "audio": 1,
    })

    np.testing.assert_allclose(
        weights,
        [0.75, 0, 0.25, 0, 0, 0, 0],
    )


def test_complete_identical_evidence():
    result = calculate_connection_scores(
        np.ones(7),
        np.ones(7),
    )

    assert result["observed_strength"] == pytest.approx(1)
    assert result["evidence_coverage"] == pytest.approx(1)
    assert result["ranking_score"] == pytest.approx(1)


def test_geography_only_default_weights():
    similarities = np.full(7, np.nan)
    evidence = np.zeros(7)

    similarities[5] = 1
    evidence[5] = 1

    result = calculate_connection_scores(
        similarities, evidence
    )

    assert result["observed_strength"] == pytest.approx(1)
    assert result["evidence_coverage"] == pytest.approx(0.05)
    assert result["ranking_score"] == pytest.approx(0.05)


def test_partial_audio_evidence():
    similarities = np.full(7, np.nan)
    evidence = np.zeros(7)

    similarities[2] = 0.8
    evidence[2] = 0.5

    result = calculate_connection_scores(
        similarities,
        evidence,
        weights={"audio": 1},
    )

    assert result["observed_strength"] == pytest.approx(0.8)
    assert result["evidence_coverage"] == pytest.approx(0.5)
    assert result["ranking_score"] == pytest.approx(0.4)


def test_no_evidence():
    result = calculate_connection_scores(
        np.full(7, np.nan),
        np.zeros(7),
    )

    assert np.isnan(result["observed_strength"])
    assert result["evidence_coverage"] == 0
    assert result["ranking_score"] == 0


def test_missing_differs_from_dissimilar():
    missing = calculate_connection_scores(
        [0.8, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
        [1, 0, 0, 0, 0, 0, 0],
        weights={"genre": 1, "audio": 1},
    )

    dissimilar = calculate_connection_scores(
        [0.8, np.nan, 0, np.nan, np.nan, np.nan, np.nan],
        [1, 0, 1, 0, 0, 0, 0],
        weights={"genre": 1, "audio": 1},
    )

    assert missing["ranking_score"] == pytest.approx(
        dissimilar["ranking_score"]
    )

    assert missing["observed_strength"] == pytest.approx(0.8)
    assert dissimilar["observed_strength"] == pytest.approx(0.4)

    assert missing["evidence_coverage"] == pytest.approx(0.5)
    assert dissimilar["evidence_coverage"] == pytest.approx(1)


def test_disabled_dimensions_do_not_contribute():
    result = calculate_connection_scores(
        np.ones(7),
        np.ones(7),
        weights={"history": 1},
    )

    np.testing.assert_allclose(
        result["dimension_contributions"],
        [0, 0, 0, 0, 0, 0, 1],
    )


def test_weight_scale_invariance():
    similarities = np.full(7, 0.8)
    evidence = np.full(7, 0.5)

    first = calculate_connection_scores(
        similarities,
        evidence,
        weights={"genre": 2, "audio": 3},
    )

    second = calculate_connection_scores(
        similarities,
        evidence,
        weights={"genre": 200, "audio": 300},
    )

    assert first["ranking_score"] == pytest.approx(
        second["ranking_score"]
    )


def test_contribution_reconstruction():
    similarities = np.array([
        0.8, 0.4, 0.6, 0.9, 0.2, 1.0, 0.3
    ])

    evidence = np.array([
        1, 1, 0.5, 1, 1, 1, 1
    ])

    result = calculate_connection_scores(
        similarities, evidence
    )

    assert result["ranking_score"] == pytest.approx(
        result["dimension_contributions"].sum()
    )

    assert result["ranking_score"] == pytest.approx(
        result["observed_strength"]
        * result["evidence_coverage"]
    )


def test_vectorized_scores_match_individual_comparisons():
    rng = np.random.default_rng(42)

    similarities = rng.random((100, 7))
    evidence = rng.random((100, 7))

    missing = evidence < 0.2

    evidence[missing] = 0
    similarities[missing] = np.nan

    batch = calculate_connection_scores(
        similarities, evidence
    )

    for index in range(len(similarities)):
        single = calculate_connection_scores(
            similarities[index],
            evidence[index],
        )

        for field in (
            "observed_strength",
            "evidence_coverage",
            "ranking_score",
            "dimension_contributions",
        ):
            np.testing.assert_allclose(
                batch[field][index],
                single[field],
                equal_nan=True,
            )

    for field in (
        "observed_strength",
        "evidence_coverage",
        "ranking_score",
    ):
        finite = batch[field][
            np.isfinite(batch[field])
        ]

        assert (finite >= 0).all()
        assert (finite <= 1.000001).all()


@pytest.mark.parametrize("weights", [
    {},
    {"genre": 0},
    {"genre": -1},
    {"genre": np.nan},
    {"genre": np.inf},
    {"unknown_dimension": 1},
])
def test_invalid_weights(weights):
    with pytest.raises(ValueError):
        normalize_weights(weights)


@pytest.mark.parametrize("value", [
    -0.1, 1.1, np.nan, np.inf
])
def test_invalid_evidence(value):
    evidence = np.ones(7)
    evidence[0] = value

    with pytest.raises(ValueError):
        calculate_connection_scores(
            np.ones(7), evidence
        )


@pytest.mark.parametrize("value", [
    -0.1, 1.1, np.nan, np.inf
])
def test_invalid_similarity(value):
    similarities = np.ones(7)
    similarities[0] = value

    with pytest.raises(ValueError):
        calculate_connection_scores(
            similarities, np.ones(7)
        )


def test_mismatched_shapes():
    with pytest.raises(ValueError):
        calculate_connection_scores(
            np.ones((10, 7)),
            np.ones(7),
        )


def test_invalid_dimension_count():
    with pytest.raises(ValueError):
        calculate_connection_scores(
            np.ones(6),
            np.ones(6),
        )
