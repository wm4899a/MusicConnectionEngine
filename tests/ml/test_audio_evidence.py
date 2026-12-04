import numpy as np
import pytest

from ml.album_sonic_similarity import (
    calculate_audio_evidence,
)


def test_identical_complete_profiles():
    matrix = np.array([
        [120.0, 0.8],
        [120.0, 0.8],
    ])

    result = calculate_audio_evidence(
        matrix, 0, [10.0, 0.1]
    )

    assert result["similarity"][1] == pytest.approx(1)
    assert result["coverage"][1] == pytest.approx(1)
    assert result["adjusted_score"][1] == pytest.approx(1)


def test_partial_evidence_is_symmetric():
    matrix = np.array([
        [120.0, 0.8],
        [120.0, np.nan],
    ])

    forward = calculate_audio_evidence(
        matrix, 0, [10.0, 0.1]
    )

    reverse = calculate_audio_evidence(
        matrix, 1, [10.0, 0.1]
    )

    for key in (
        "similarity",
        "coverage",
        "adjusted_score",
    ):
        assert forward[key][1] == pytest.approx(
            reverse[key][0]
        )

    assert forward["similarity"][1] == pytest.approx(1)
    assert forward["coverage"][1] == pytest.approx(0.5)
    assert forward["adjusted_score"][1] == pytest.approx(0.5)


def test_no_shared_evidence():
    matrix = np.array([
        [120.0, np.nan],
        [np.nan, 0.8],
    ])

    result = calculate_audio_evidence(
        matrix, 0, [10.0, 0.1]
    )

    assert np.isnan(result["similarity"][1])
    assert result["coverage"][1] == 0
    assert result["adjusted_score"][1] == 0


def test_missing_query():
    matrix = np.array([
        [np.nan, np.nan],
        [120.0, 0.8],
    ])

    result = calculate_audio_evidence(
        matrix, 0, [10.0, 0.1]
    )

    assert np.isnan(result["similarity"]).all()
    assert (result["coverage"] == 0).all()
    assert (result["adjusted_score"] == 0).all()


def test_exponential_distance():
    matrix = np.array([
        [120.0, 0.8],
        [130.0, 0.8],
    ])

    result = calculate_audio_evidence(
        matrix, 0, [10.0, 0.1]
    )

    expected = (np.exp(-1) + 1) / 2

    assert result["similarity"][1] == pytest.approx(
        expected
    )


def test_feature_explanation_matches_similarity():
    matrix = np.array([
        [120.0, 0.8, 3.0],
        [130.0, np.nan, 4.0],
    ])

    result = calculate_audio_evidence(
        matrix, 0, [10.0, 0.1, 1.0]
    )

    values = result["feature_similarity"][1]

    assert np.isnan(values[1])

    assert np.nanmean(values) == pytest.approx(
        result["similarity"][1]
    )

    assert np.nansum(values) / 3 == pytest.approx(
        result["adjusted_score"][1]
    )


def test_score_bounds_and_symmetry():
    rng = np.random.default_rng(42)

    matrix = rng.normal(size=(20, 6))
    matrix[rng.random(matrix.shape) < 0.2] = np.nan

    scales = np.ones(6)

    for key in (
        "similarity",
        "coverage",
        "adjusted_score",
    ):
        scores = np.stack([
            calculate_audio_evidence(
                matrix, index, scales
            )[key]
            for index in range(len(matrix))
        ])

        np.testing.assert_allclose(
            scores, scores.T, equal_nan=True
        )

        finite = scores[np.isfinite(scores)]

        assert (finite >= 0).all()
        assert (finite <= 1.000001).all()


@pytest.mark.parametrize(
    "scales",
    [
        [0.0, 1.0],
        [-1.0, 1.0],
        [np.nan, 1.0],
        [np.inf, 1.0],
        [1.0],
    ],
)
def test_invalid_scales(scales):
    with pytest.raises(ValueError):
        calculate_audio_evidence(
            np.array([[120.0, 0.8]]),
            0,
            scales,
        )
