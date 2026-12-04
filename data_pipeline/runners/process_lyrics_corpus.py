"""Batch semantic processing of stored research lyrics."""

import argparse
from collections import Counter
from time import perf_counter

from database.connection import get_connection
from ml.lyrical_model_cache import _load_model
from ml.lyrical_insights import GENERATOR_VERSION

from data_pipeline.runners.generate_lyrical_semantics import (
    generate_profile,
    PROCESSOR_VERSION,
    MAX_TOKENS,
)

from data_pipeline.runners.generate_lyrical_insights import (
    generate_insights,
)


def load_pending(limit):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                SELECT l.lyric_id, r.title
                FROM recording_lyrics l
                JOIN recordings r USING (recording_id)
                WHERE l.identity_status = 'approved'
                  AND l.rights_status = 'verified'
                  AND l.storage_permitted
                  AND l.analysis_permitted
                  AND l.lyrics_text IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1
                      FROM lyric_semantic_profiles p
                      JOIN lyric_insights i
                          ON i.profile_id = p.profile_id
                      WHERE p.lyric_id = l.lyric_id
                        AND p.content_sha256 = l.content_sha256
                        AND p.processor_version = %s
                        AND p.max_tokens = %s
                        AND p.model_name = %s
                        AND p.model_revision = %s
                        AND i.generator_version = %s
                  )
                ORDER BY l.lyric_id
                LIMIT %s
            """, (
                PROCESSOR_VERSION,
                MAX_TOKENS,
                "intfloat/multilingual-e5-small",
                "ada7b62be30f82b0bc5da131b0477721c8fc14e9",
                GENERATOR_VERSION,
                limit,
            ))

            rows = cur.fetchall()

        conn.rollback()

    return rows


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("Limit must be positive")

    rows = load_pending(args.limit)

    print("\nLYRICAL CORPUS PROCESSING")
    print("=" * 75)
    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("Pending lyrics:", len(rows))

    if not args.apply:
        print("DATABASE MODIFICATIONS: 0")
        return

    counts = Counter()
    start = perf_counter()

    for index, (lid, title) in enumerate(rows, 1):

        try:

            profile = generate_profile(lid, apply=True)

            insight = generate_insights(
                profile["profile_id"],
                apply=True,
            )

            counts[f"semantics:{profile['status']}"] += 1
            counts[f"insights:{insight['status']}"] += 1
            counts["completed"] += 1

            if index % 25 == 0 or index == len(rows):

                elapsed = perf_counter() - start

                print(
                    f"[{index:,}/{len(rows):,}] "
                    f"Completed: {counts['completed']:,} | "
                    f"Failed: {counts['failed']:,} | "
                    f"Elapsed: {elapsed:.2f}s",
                    flush=True,
                )

        except Exception as exc:

            counts["failed"] += 1

            print(
                f"FAILED: Lyric {lid} | "
                f"{type(exc).__name__}",
                flush=True,
            )

    elapsed = perf_counter() - start
    cache = _load_model.cache_info()

    print("\nCORPUS PROCESSING SUMMARY")
    print("=" * 75)

    for key, value in sorted(counts.items()):
        print(f"{key:<40} {value:>10,}")

    print("Model loads:", cache.misses)
    print("Model cache hits:", cache.hits)
    print(f"Total time: {elapsed:.3f}s")

    if counts["completed"]:

        average = elapsed / counts["completed"]

        print(f"Seconds per completed lyric: {average:.3f}")
        print(f"Lyrics per second: {1 / average:.2f}")

    print("INTERPRETATIONS AUTOMATICALLY APPROVED: 0")
    print("CORPUS PROCESSING COMPLETE")

    if counts["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
