import json
from collections import Counter

import numpy as np
import pytest

from ml.connection_scoring import DIMENSIONS
from scripts import evaluate_unified_connections as benchmark


@pytest.mark.parametrize("year, expected", [
    (None, "unknown"),
    (1920, "pre_1950"),
    (1949, "pre_1950"),
    (1950, "1950_1969"),
    (1969, "1950_1969"),
    (1970, "1970_1989"),
    (1989, "1970_1989"),
    (1990, "1990_2009"),
    (2009, "1990_2009"),
    (2010, "2010_present"),
    (2026, "2010_present"),
])
def test_historical_period(year, expected):
    assert benchmark.historical_period(year) == expected


@pytest.mark.parametrize("countries, expected", [
    ([], "unknown"),
    (["US"], "us_associated"),
    (["BR"], "non_us"),
    (["US", "JM"], "us_associated"),
    (["BR", "JM"], "non_us"),
])
def test_geographical_group(countries, expected):
    assert benchmark.geographical_group(countries) == expected


def sample_metadata():
    return {
        aid: {
            "title": f"Album {aid}",
            "year": 1975,
            "countries": (
                ["US"] if aid <= 5 else ["BR"]
            ),
        }
        for aid in range(1, 11)
    }


def test_stratified_sampling():
    metadata = sample_metadata()

    references = benchmark.select_references(
        list(metadata), metadata
    )

    counts = Counter(
        row["geographical_group"]
        for row in references
    )

    assert counts == {
        "us_associated": 2,
        "non_us": 2,
    }

    assert len({
        row["album_id"] for row in references
    }) == 4


def test_sampling_is_reproducible():
    metadata = sample_metadata()

    first = benchmark.select_references(
        list(metadata), metadata
    )

    second = benchmark.select_references(
        list(reversed(metadata)), metadata
    )

    assert first == second


def test_unknown_date_excluded():
    metadata = {
        1: {
            "title": "Unknown date",
            "year": None,
            "countries": ["BR"],
        }
    }

    assert benchmark.select_references(
        [1], metadata
    ) == []


def test_small_stratum():
    metadata = {
        1: {
            "title": "Album 1",
            "year": 1930,
            "countries": ["JM"],
        }
    }

    selected = benchmark.select_references(
        [1], metadata
    )

    assert len(selected) == 1
    assert selected[0]["stratum_population"] == 1


def test_pooled_geographical_exposure():
    experiments = [
        {
            "recommended_album_ids": [1, 2],
            "mean_observed_strength": 0.8,
            "mean_evidence_coverage": 0.5,
            "baseline_jaccard": 1.0,
        },
        {
            "recommended_album_ids": [1, 3],
            "mean_observed_strength": 0.6,
            "mean_evidence_coverage": 0.7,
            "baseline_jaccard": 0.5,
        },
    ]

    result = benchmark.summarize(
        experiments,
        {
            1: ["US"],
            2: ["BR"],
            3: ["JM"],
        },
    )

    assert result["reference_count"] == 2
    assert result["recommendations"] == 4
    assert result["unique_recommended_albums"] == 3

    assert result["us_share"] == pytest.approx(0.5)
    assert result["geographical_hhi"] == pytest.approx(0.375)

    assert result["mean_observed_strength"] == pytest.approx(0.7)
    assert result["mean_evidence_coverage"] == pytest.approx(0.6)
    assert result["mean_baseline_jaccard"] == pytest.approx(0.75)


def test_benchmark_report_generation(monkeypatch, tmp_path):
    metadata = sample_metadata()

    class FakeEngine:

        album_ids = list(metadata)

        def __init__(self):
            self.calls = []

        def score_catalog(self, album_id):
            self.calls.append(album_id)

            shape = (
                len(self.album_ids),
                len(DIMENSIONS),
            )

            return {
                "similarities": np.full(shape, 0.5),
                "evidence": np.ones(shape),
            }

    engine = FakeEngine()

    monkeypatch.setattr(
        benchmark,
        "load_unified_engine",
        lambda: (engine, {}, {}, {}),
    )

    monkeypatch.setattr(
        benchmark,
        "load_catalog_metadata",
        lambda: metadata,
    )

    output = tmp_path / "benchmark.json"

    benchmark.run(output)

    report = json.loads(output.read_text())

    assert report["configuration"]["catalog_size"] == 10
    assert report["configuration"]["reference_count"] == 4

    assert len(report["weighting_summary"]) == 16
    assert len(report["penalty_summary"]) == 7
    assert len(report["reference_details"]) == 4

    # Evidence calculated only once per reference.
    assert len(engine.calls) == 4

    for row in report["reference_details"]:
        assert (
            row["weighting"]["baseline"]["recommended_album_ids"]
            == row["penalties"]["1.0"]["recommended_album_ids"]
        )
