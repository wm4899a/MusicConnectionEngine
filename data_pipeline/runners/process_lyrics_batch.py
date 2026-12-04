"""Process a collection of authorized recording lyrics."""

import argparse
from collections import Counter
from pathlib import Path

from database.connection import get_connection

from data_pipeline.runners.import_recording_lyrics import (
    prepare_lyrics,
    import_lyrics,
)

from data_pipeline.runners.generate_lyrical_semantics import (
    generate_profile,
)

from data_pipeline.runners.generate_lyrical_insights import (
    generate_insights,
)


def get_lyric_id(record):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT lyric_id
                FROM recording_lyrics
                WHERE recording_id = %s
                  AND source_name = %s
                  AND source_record_id = %s
                  AND source_version = %s
                  AND content_sha256 = %s
                  AND identity_status = 'approved'
                  AND rights_status = 'verified'
                  AND analysis_permitted
            """, (
                record["recording_id"],
                record["source_name"],
                record["source_record_id"],
                record["source_version"],
                record["content_sha256"],
            ))

            row = cur.fetchone()

        conn.rollback()

    if row is None:
        raise ValueError("Authorized lyrics not found")

    return row[0]


def process_manifest(path, *, apply=False):

    record = prepare_lyrics(path)

    ingestion = import_lyrics(
        record,
        apply=apply,
    )

    result = {
        "recording_id": record["recording_id"],
        "ingestion": ingestion["status"],
        "semantics": "not_processed",
        "insights": "not_processed",
    }

    if not apply:
        return result

    if not record["analysis_permitted"]:

        result["semantics"] = "not_permitted"
        result["insights"] = "not_permitted"

        return result

    lyric_id = get_lyric_id(record)

    profile = generate_profile(
        lyric_id,
        apply=True,
    )

    result["semantics"] = profile["status"]

    insight = generate_insights(
        profile["profile_id"],
        apply=True,
    )

    result["insights"] = insight["status"]

    return result


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("directory", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int)

    args = parser.parse_args()

    if not args.directory.is_dir():
        parser.error("Directory does not exist")

    if args.limit is not None and args.limit < 1:
        parser.error("Limit must be positive")

    manifests = sorted(
        args.directory.rglob("manifest.json")
    )

    if args.limit is not None:
        manifests = manifests[:args.limit]

    if not manifests:
        parser.error("No lyrics manifests found")

    counts = Counter()

    print("\nLYRICS BATCH PROCESSING")
    print("=" * 75)
    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("Manifests:", len(manifests))

    for index, path in enumerate(manifests, 1):

        try:

            result = process_manifest(
                path,
                apply=args.apply,
            )

            for key in (
                "ingestion",
                "semantics",
                "insights",
            ):
                counts[
                    f"{key}:{result[key]}"
                ] += 1

            counts["completed"] += 1

            print(
                f"[{index}/{len(manifests)}] "
                f"Recording {result['recording_id']} "
                f"| {result['ingestion']} "
                f"| {result['semantics']} "
                f"| {result['insights']}",
                flush=True,
            )

        except Exception as exc:

            counts["failed"] += 1

            print(
                f"[{index}/{len(manifests)}] "
                f"FAILED: {path.name} "
                f"({type(exc).__name__})",
                flush=True,
            )

    print("\nBATCH SUMMARY")
    print("=" * 75)

    for key, value in sorted(counts.items()):
        print(f"{key:<45} {value:>10,}")

    print("INTERPRETATIONS AUTOMATICALLY APPROVED: 0")
    print("LYRICS BATCH COMPLETE")

    if counts["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
