import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from data_pipeline.album_metadata.enrichment import enrich_album


DEFAULT_ROOT = Path("data_pipeline/data/albums")


def load_manifest(path):
    with path.open(encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))

    indexed = {
        int(row["album_id"]): row
        for row in rows
    }

    if len(indexed) != len(rows):
        raise ValueError(f"Duplicate album IDs in {path}")

    return indexed


def load_payloads(root):
    samples = load_manifest(
        root / "metadata_pilot_sample.csv"
    )

    results = load_manifest(
        root / "metadata_pilot_results.csv"
    )

    cache = root / "metadata_pilot_raw"

    if set(samples) != set(results):
        raise ValueError("Manifest album identities differ.")

    for album_id, sample in samples.items():
        result = results[album_id]

        if result["status"] != "success":
            continue

        release_mbid = result["release_id"]

        data = json.loads(
            (cache / f"{album_id}_{release_mbid}.json")
            .read_text(encoding="utf-8")
        )

        editions = json.loads(
            (cache / f"{album_id}_editions.json")
            .read_text(encoding="utf-8")
        )

        provenance = {
            "sample": sample,
            "result": result,
            "editions": editions,
        }

        yield album_id, data, provenance


def import_batch(root, dry_run=True, limit=None):
    if limit is not None and limit < 1:
        raise ValueError("Limit must be positive.")

    totals = Counter()
    failures = []

    payloads = list(load_payloads(root))

    if limit is not None:
        payloads = payloads[:limit]

    print("CACHED METADATA ENRICHMENT")
    print("=" * 65)
    print("Mode:", "DRY RUN" if dry_run else "PERMANENT")
    print("Albums selected:", len(payloads))

    for index, (album_id, data, provenance) in enumerate(
        payloads, start=1
    ):
        try:
            result = enrich_album(
                album_id,
                data,
                dry_run=dry_run,
                provenance=provenance,
            )

            totals["succeeded"] += 1

            for key in [
                "recordings",
                "tracks",
                "personnel",
                "credits",
                "instrument_associations",
                "label_associations",
                "place_relationships",
            ]:
                totals[key] += result[key]

            totals["new_source_records"] += int(
                result["source_inserted"]
            )

            print(
                f"[{index}/{len(payloads)}] "
                f"PASS | {data['title']}"
            )

        except Exception as exc:
            totals["failed"] += 1

            failures.append({
                "album_id": album_id,
                "error": str(exc),
            })

            print(
                f"[{index}/{len(payloads)}] "
                f"FAIL | {album_id} | {exc}"
            )

    print("\nBATCH SUMMARY")
    print("=" * 65)

    for key, value in totals.items():
        print(f"{key:<30} {value}")

    return {
        "totals": dict(totals),
        "failures": failures,
        "dry_run": dry_run,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Import cached album metadata."
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Permanently commit metadata imports.",
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    result = import_batch(
        root=args.root,
        dry_run=not args.apply,
        limit=args.limit,
    )

    return 1 if result["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())