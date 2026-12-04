import numpy as np
import pytest

from ml.connection_scoring import DIMENSIONS

from ml.connection_evaluation import (
    evaluation_scenarios,
    evaluate_rankings,
)


def sample():
    similarities = np.array([
        [1, 1, 1, 1, 1, 1, 1],
        [1, 0, 0, 0, 0, 0, 0],
        [0, 0, 1, 0, 0, 0, 0],
        [0, 0, 0, 0, 0, 0, 0],
    ], dtype=float)

    evidence = np.ones_like(similarities)

    return similarities, evidence, [10, 20, 30, 40]


def test_all_evaluation_scenarios():
    scenarios = evaluation_scenarios()

    assert len(scenarios) == 2 * len(DIMENSIONS) + 2

    for dimension in DIMENSIONS:
        assert dimension in scenarios[f"only_{dimension}"]
        assert dimension not in scenarios[f"without_{dimension}"]


def test_baseline_ranking():
    s, e, ids = sample()

    results = evaluate_rankings(s, e, ids, 10, k=2)

    baseline = results["baseline"]

    assert baseline["recommended_album_ids"] == [20, 30]
    assert baseline["positive_candidates"] == 2
    assert baseline["baseline_jaccard"] == pytest.approx(1)


def test_genre_ablation_changes_ranking():
    s, e, ids = sample()

    results = evaluate_rankings(s, e, ids, 10, k=1)

    assert results["baseline"]["recommended_album_ids"] == [20]

    removed = results["without_genre"]

    assert removed["recommended_album_ids"] == [30]
    assert removed["baseline_overlap"] == 0
    assert removed["baseline_jaccard"] == 0


def test_dimension_only_ranking():
    s, e, ids = sample()

    results = evaluate_rankings(s, e, ids, 10)

    assert results["only_genre"]["recommended_album_ids"] == [20]
    assert results["only_audio"]["recommended_album_ids"] == [30]


def test_empty_evidence():
    s, e, ids = sample()

    s[:] = np.nan
    e[:] = 0

    results = evaluate_rankings(s, e, ids, 10)

    for result in results.values():
        assert result["recommended_album_ids"] == []
        assert result["mean_evidence_coverage"] is None
        assert result["baseline_jaccard"] is None


def test_deterministic_tie_breaking():
    s = np.ones((3, len(DIMENSIONS)))
    e = np.ones_like(s)

    results = evaluate_rankings(
        s, e, [30, 20, 10], 30
    )

    assert results["baseline"]["recommended_album_ids"] == [10, 20]


def test_duplicate_album_ids_rejected():
    s, e, ids = sample()

    with pytest.raises(ValueError):
        evaluate_rankings(s, e, [10, 20, 20, 40], 10)


def test_unknown_reference_rejected():
    s, e, ids = sample()

    with pytest.raises(ValueError):
        evaluate_rankings(s, e, ids, 999)


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_invalid_limit(k):
    s, e, ids = sample()

    with pytest.raises(ValueError):
        evaluate_rankings(s, e, ids, 10, k=k)
