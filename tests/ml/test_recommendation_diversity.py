import numpy as np
import pytest

from ml.recommendation_diversity import (
    geographical_metrics,
    evaluate_evidence_penalties,
)


def test_single_country_concentration():
    result = geographical_metrics(
        [1, 2], {1: {"US"}, 2: {"US"}}
    )

    assert result["us_share"] == 1
    assert result["geographical_hhi"] == 1


def test_balanced_geography():
    result = geographical_metrics(
        [1, 2, 3],
        {1: {"US"}, 2: {"BR"}, 3: {"JM"}},
    )

    assert result["unique_countries"] == 3
    assert result["us_share"] == pytest.approx(1 / 3)
    assert result["geographical_hhi"] == pytest.approx(1 / 3)


def test_multinational_attribution():
    result = geographical_metrics(
        [1], {1: {"US", "BR"}}
    )

    assert result["us_share"] == 0.5
    assert result["geographical_hhi"] == 0.5
    assert sum(result["country_distribution"].values()) == 1


def test_unknown_geography():
    result = geographical_metrics(
        [1, 2], {1: {"US"}}
    )

    assert result["geographical_coverage"] == 0.5
    assert result["us_share"] == 1


def test_no_known_geography():
    result = geographical_metrics([1, 2], {})

    assert result["us_share"] is None
    assert result["geographical_hhi"] is None


def test_empty_recommendations():
    result = geographical_metrics([], {})

    assert result["recommendations"] == 0
    assert result["geographical_coverage"] is None


def test_penalty_changes_geographical_exposure():
    similarities = np.full((3, 7), np.nan)
    evidence = np.zeros((3, 7))

    similarities[:, 0] = [1, 0.9, 0.6]
    evidence[:, 0] = [1, 0.3, 0.8]

    results = evaluate_evidence_penalties(
        similarities,
        evidence,
        [10, 20, 30],
        10,
        {20: {"BR"}, 30: {"US"}},
        weights={"genre": 1},
        k=1,
    )

    assert results[1.0]["recommended_album_ids"] == [30]
    assert results[1.0]["us_share"] == 1

    assert results[0.0]["recommended_album_ids"] == [20]
    assert results[0.0]["us_share"] == 0

    assert results[0.0]["baseline_overlap"] == 0


def test_no_evidence_never_recommended():
    results = evaluate_evidence_penalties(
        np.full((3, 7), np.nan),
        np.zeros((3, 7)),
        [10, 20, 30],
        10,
        {},
    )

    for result in results.values():
        assert result["recommended_album_ids"] == []
