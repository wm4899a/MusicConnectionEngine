"""Reproducible full-catalog connection ranking benchmark."""

import argparse
import json
import random

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from time import perf_counter

from database.connection import get_connection

from ml.connection_scoring import (
    DIMENSIONS,
    DEFAULT_WEIGHTS,
)

from ml.connection_evaluation import evaluate_rankings

from ml.recommendation_diversity import (
    geographical_metrics,
    evaluate_evidence_penalties,
)

from ml.unified_album_engine import load_unified_engine


SEED = 42
PER_STRATUM = 2
TOP_K = 10


def historical_period(year):
    if year is None:
        return "unknown"
    if year < 1950:
        return "pre_1950"
    if year < 1970:
        return "1950_1969"
    if year < 1990:
        return "1970_1989"
    if year < 2010:
        return "1990_2009"

    return "2010_present"


def geographical_group(countries):
    if not countries:
        return "unknown"
    if "US" in countries:
        return "us_associated"

    return "non_us"


def load_catalog_metadata():
    metadata = {}

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                SELECT
                    al.album_id,
                    al.title,
                    CASE
                        WHEN al.release_date_raw ~ '^[0-9]{4}($|-)'
                        THEN LEFT(al.release_date_raw, 4)::int
                        ELSE EXTRACT(YEAR FROM al.release_date)::int
                    END AS year,
                    ARRAY_AGG(DISTINCT ar.country)
                        FILTER (
                            WHERE ar.country IS NOT NULL
                            AND ar.country <> ''
                        )
                FROM albums al
                LEFT JOIN artist_albums aa USING (album_id)
                LEFT JOIN artists ar USING (artist_id)
                GROUP BY
                    al.album_id,
                    al.title,
                    al.release_date_raw,
                    al.release_date
            """)

            for aid, title, year, countries in cur:
                metadata[aid] = {
                    "title": title,
                    "year": year,
                    "countries": sorted(countries or []),
                }

        conn.rollback()

    return metadata


def select_references(album_ids, metadata):
    strata = defaultdict(list)

    for aid in sorted(album_ids):
        row = metadata[aid]

        period = historical_period(row["year"])

        if period == "unknown":
            continue

        geography = geographical_group(
            row["countries"]
        )

        strata[(period, geography)].append(aid)

    rng = random.Random(SEED)
    references = []

    for key, candidates in sorted(strata.items()):
        selected = rng.sample(
            candidates,
            min(PER_STRATUM, len(candidates)),
        )

        for aid in selected:
            references.append({
                "album_id": aid,
                "period": key[0],
                "geographical_group": key[1],
                "stratum_population": len(candidates),
                **metadata[aid],
            })

    return references


def summarize(experiments, album_countries):
    pooled = [
        aid
        for row in experiments
        for aid in row["recommended_album_ids"]
    ]

    def average(field):
        values = [
            row[field]
            for row in experiments
            if row[field] is not None
        ]

        return mean(values) if values else None

    return {
        "reference_count": len(experiments),
        "unique_recommended_albums": len(set(pooled)),
        "mean_observed_strength": average(
            "mean_observed_strength"
        ),
        "mean_evidence_coverage": average(
            "mean_evidence_coverage"
        ),
        "mean_baseline_jaccard": average(
            "baseline_jaccard"
        ),
        **geographical_metrics(pooled, album_countries),
    }


def run(output):
    started = perf_counter()

    print("Loading unified connection engine...", flush=True)

    load_started = perf_counter()

    engine, _, _, _ = load_unified_engine()

    load_seconds = perf_counter() - load_started

    album_ids = [int(aid) for aid in engine.album_ids]

    metadata = load_catalog_metadata()

    if not set(album_ids) <= metadata.keys():
        raise RuntimeError("Catalog metadata mismatch")

    album_countries = {
        aid: metadata[aid]["countries"]
        for aid in album_ids
    }

    references = select_references(
        album_ids, metadata
    )

    if not references:
        raise RuntimeError("No reference albums selected")

    print(f"Catalog releases: {len(album_ids):,}")
    print(f"Engine loading:   {load_seconds:.3f}s")
    print(f"Reference albums: {len(references):,}")

    weight_results = defaultdict(list)
    penalty_results = defaultdict(list)
    details = []

    for index, reference in enumerate(references, 1):
        aid = reference["album_id"]

        before = perf_counter()

        evidence = engine.score_catalog(aid)

        scoring_seconds = perf_counter() - before

        before = perf_counter()

        weighting = evaluate_rankings(
            evidence["similarities"],
            evidence["evidence"],
            album_ids,
            aid,
            k=TOP_K,
        )

        penalties = evaluate_evidence_penalties(
            evidence["similarities"],
            evidence["evidence"],
            album_ids,
            aid,
            album_countries,
            k=TOP_K,
        )

        evaluation_seconds = perf_counter() - before

        for name, result in weighting.items():
            weight_results[name].append(result)

        for alpha, result in penalties.items():
            penalty_results[str(alpha)].append(result)

        details.append({
            "reference": reference,
            "scoring_seconds": scoring_seconds,
            "evaluation_seconds": evaluation_seconds,
            "weighting": weighting,
            "penalties": penalties,
        })

        print(
            f"[{index}/{len(references)}] "
            f"{reference['title']} | "
            f"{reference['period']} | "
            f"{reference['geographical_group']} | "
            f"scoring={scoring_seconds:.3f}s | "
            f"experiments={evaluation_seconds:.3f}s",
            flush=True,
        )

    report = {
        "configuration": {
            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "seed": SEED,
            "top_k": TOP_K,
            "references_per_stratum": PER_STRATUM,
            "dimensions": list(DIMENSIONS),
            "default_weights": DEFAULT_WEIGHTS,
            "catalog_size": len(album_ids),
            "reference_count": len(references),
        },
        "performance": {
            "engine_load_seconds": load_seconds,
            "mean_scoring_seconds": mean(
                row["scoring_seconds"]
                for row in details
            ),
            "total_seconds": perf_counter() - started,
        },
        "catalog_geography": geographical_metrics(
            album_ids, album_countries
        ),
        "weighting_summary": {
            name: summarize(rows, album_countries)
            for name, rows in weight_results.items()
        },
        "penalty_summary": {
            alpha: summarize(rows, album_countries)
            for alpha, rows in penalty_results.items()
        },
        "reference_details": details,
    }

    output.parent.mkdir(parents=True, exist_ok=True)

    temporary = output.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    temporary.replace(output)

    print("\nEVIDENCE PENALTY RESULTS")
    print("=" * 95)

    print(
        f"{'Alpha':>7}"
        f"{'US share':>12}"
        f"{'Geo HHI':>12}"
        f"{'Codes':>10}"
        f"{'Strength':>12}"
        f"{'Coverage':>12}"
        f"{'Overlap':>12}"
    )

    def fmt(value):
        return f"{value:.4f}" if value is not None else "N/A"

    for alpha, row in report["penalty_summary"].items():
        print(
            f"{alpha:>7}"
            f"{fmt(row['us_share']):>12}"
            f"{fmt(row['geographical_hhi']):>12}"
            f"{row['unique_countries']:>10}"
            f"{fmt(row['mean_observed_strength']):>12}"
            f"{fmt(row['mean_evidence_coverage']):>12}"
            f"{fmt(row['mean_baseline_jaccard']):>12}"
        )

    print("\nDIMENSION ABLATION RESULTS")
    print("=" * 65)

    for name, row in report["weighting_summary"].items():
        print(
            f"{name:<25}"
            f"overlap={fmt(row['mean_baseline_jaccard'])}"
            f" | exposure={row['unique_recommended_albums']:,}"
        )

    print("\nPERFORMANCE")

    for name, value in report["performance"].items():
        print(f"{name:<30} {value:.3f}s")

    print(f"\nReport: {output}")
    print("BENCHMARK COMPLETE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "reports/connection_evaluation/"
            "unified_baseline.json"
        ),
    )

    args = parser.parse_args()

    run(args.output)
