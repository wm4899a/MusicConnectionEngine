"""Reproduce the unified connection engine evaluation."""

import json
from collections import Counter
from statistics import mean

import numpy as np

from ml.connection_scoring import DEFAULT_WEIGHTS
from ml.unified_album_engine import load_unified_engine


SEED = 42
SAMPLES_PER_GROUP = 8
TOP_K = 10

CONFIGURATIONS = {
    "genre_only": ({"genre": 1}, None),
    "musical_hybrid": ({
        "genre": 0.50,
        "instrument": 0.20,
        "audio": 0.30,
    }, None),
    "without_geography": ({
        name: weight
        for name, weight in DEFAULT_WEIGHTS.items()
        if name != "geography"
    }, None),
    "full_unified": (None, None),
    "balanced_discovery": (None, 2),
    "broad_discovery": (None, 1),
}


def evaluate(engine):
    availability = np.column_stack([
        engine.has_genres,
        engine.has_instruments,
        np.isfinite(engine.sonic.audio_matrix).any(axis=1),
        engine.musical.personnel.counts > 0,
        engine.musical.works.counts > 0,
        engine.geography.index.counts > 0,
        engine.history.available,
    ])

    counts = availability.sum(axis=1)

    groups = {
        "geography_only": (
            (counts == 1) & availability[:, 5]
        ),
        "other_single_modality": (
            (counts == 1) & ~availability[:, 5]
        ),
        "moderate_evidence": (
            (counts >= 2) & (counts <= 3)
        ),
        "strong_evidence": (
            (counts >= 4) & (counts <= 5)
        ),
        "extensive_evidence": counts >= 6,
        "no_evidence": counts == 0,
    }

    rng = np.random.default_rng(SEED)

    samples = {}

    for group, mask in groups.items():
        positions = np.flatnonzero(mask)

        selected = rng.choice(
            positions,
            size=min(SAMPLES_PER_GROUP, len(positions)),
            replace=False,
        )

        samples[group] = [
            int(engine.album_ids[position])
            for position in selected
        ]

    metrics = {}

    for name, (weights, maximum) in CONFIGURATIONS.items():
        records = []
        exposure = Counter()

        for group, album_ids in samples.items():
            for album_id in album_ids:
                rows = engine.recommend(
                    album_id,
                    limit=TOP_K,
                    weights=weights,
                    different_artist=True,
                    max_per_artist=maximum,
                )

                frequencies = Counter(
                    artist_id
                    for row in rows
                    for artist_id in row["artist_ids"]
                )

                exposure.update(
                    row["album_id"] for row in rows
                )

                if maximum is not None:
                    assert all(
                        value <= maximum
                        for value in frequencies.values()
                    )

                records.append({
                    "group": group,
                    "album_id": album_id,
                    "results": len(rows),
                    "covered": bool(rows),
                    "score_at_k": sum(
                        row["ranking_score"]
                        for row in rows
                    ) / TOP_K,
                    "dominant_share": (
                        max(frequencies.values(), default=0)
                        / len(rows) if rows else 0
                    ),
                    "unique_artists": len(frequencies),
                    "evidence_coverage": (
                        mean(
                            row["evidence_coverage"]
                            for row in rows
                        ) if rows else 0
                    ),
                    "candidate_modalities": (
                        mean(
                            int(counts[engine.indices[row["album_id"]]])
                            for row in rows
                        ) if rows else 0
                    ),
                })

        successful = [
            row for row in records if row["covered"]
        ]

        def successful_mean(field):
            return (
                mean(row[field] for row in successful)
                if successful else None
            )

        metrics[name] = {
            "queries": len(records),
            "query_coverage": mean(
                row["covered"] for row in records
            ),
            "mean_results": mean(
                row["results"] for row in records
            ),
            "complete_top_k_lists": sum(
                row["results"] == TOP_K for row in records
            ),
            "distinct_albums": len(exposure),
            "mean_unique_artists": successful_mean(
                "unique_artists"
            ),
            "mean_dominant_artist_share": successful_mean(
                "dominant_share"
            ),
            "mean_evidence_coverage": successful_mean(
                "evidence_coverage"
            ),
            "mean_candidate_modalities": successful_mean(
                "candidate_modalities"
            ),
            "mean_score_at_k": mean(
                row["score_at_k"] for row in records
            ),
        }

    baseline = metrics["full_unified"]["mean_score_at_k"]

    for name in (
        "full_unified",
        "balanced_discovery",
        "broad_discovery",
    ):
        metrics[name]["score_retention"] = (
            metrics[name]["mean_score_at_k"] / baseline
            if baseline else None
        )

    return {
        "catalog_albums": len(engine.album_ids),
        "seed": SEED,
        "top_k": TOP_K,
        "samples_per_group": SAMPLES_PER_GROUP,
        "sampled_album_ids": samples,
        "configurations": metrics,
    }


def main():
    engine, _, _, _ = load_unified_engine()

    print(json.dumps(
        evaluate(engine),
        indent=2,
        allow_nan=False,
    ))


if __name__ == "__main__":
    main()
