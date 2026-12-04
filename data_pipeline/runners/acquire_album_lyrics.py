"""Acquire lyrics for a planned set of album recordings."""

import argparse
import json
import time

from collections import Counter
from pathlib import Path

import requests

from database.connection import get_connection

from data_pipeline.runners.acquire_lrclib_lyrics import (
    validate_response,
    load_review,
    build_record,
    import_lyrics,
)


def load_manifest(path):
    """Validate the acquisition manifest."""

    plan = json.loads(path.read_text())

    ids = plan["recording_ids"]
    budget = plan["request_budget"]

    if type(budget) is not int or budget < 1:
        raise ValueError("Invalid manifest budget")

    if not isinstance(ids, list):
        raise ValueError("Invalid recording list")

    if any(type(rid) is not int or rid < 1 for rid in ids):
        raise ValueError("Invalid recording identity")

    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate recording identities")

    if len(ids) > budget:
        raise ValueError("Manifest exceeds request budget")

    return ids


def order_candidates(recording_ids, rows):
    """Preserve manifest order and exclude ambiguous sources."""

    grouped = {}

    for row in rows:
        grouped.setdefault(row[0], []).append(row)

    return [
        grouped[rid][0]
        for rid in recording_ids
        if len(grouped.get(rid, [])) == 1
    ]


def load_candidates(recording_ids):
    """Refresh candidate eligibility before acquisition."""

    if not recording_ids:
        return []

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                SELECT
                    l.recording_id,
                    l.source_record_id,
                    l.identity_evidence,
                    r.title,
                    r.length_ms
                FROM recording_lyrics l
                JOIN recordings r USING (recording_id)
                WHERE l.recording_id = ANY(%s)
                  AND l.source_name = 'LRCLIB'
                  AND l.source_version = '2025-03-19'
                  AND l.identity_status = 'candidate'
                  AND r.length_ms > 0
                  AND NOT EXISTS (
                      SELECT 1
                      FROM recording_lyrics existing
                      WHERE existing.recording_id = l.recording_id
                        AND existing.lyrics_text IS NOT NULL
                  )
            """, (recording_ids,))

            rows = cur.fetchall()

        conn.rollback()

    return order_candidates(recording_ids, rows)


def acquire(candidates, review, reviewed_at):
    """Acquire validated lyrics with conservative stop conditions."""

    counts = Counter()

    with requests.Session() as session:

        session.headers.update({
            "User-Agent": (
                "MusicConnectionEngine/0.1 "
                "(https://github.com/wm4899a/MusicConnectionEngine)"
            )
        })

        for index, candidate in enumerate(candidates, 1):

            rid, source_id, evidence, title, length = candidate

            try:
                url = (
                    "https://lrclib.net/api/get/"
                    f"{int(source_id)}"
                )

                counts["requests"] += 1

                response = session.get(
                    url,
                    timeout=30,
                    allow_redirects=False,
                )

                status = response.status_code

                if (
                    status in (401, 403, 429)
                    or status >= 500
                ):
                    counts["server_stop"] += 1

                    print(f"Stopping on HTTP {status}")
                    print(
                        "Retry-After:",
                        response.headers.get("Retry-After"),
                    )

                    break

                if status != 200:
                    counts[f"http_{status}"] += 1
                    continue

                text = validate_response(
                    candidate,
                    response.json(),
                )

                counts["validated"] += 1

                record = build_record(
                    candidate,
                    text,
                    review,
                    reviewed_at,
                )

                result = import_lyrics(
                    record,
                    apply=True,
                )

                counts[result["status"]] += 1

                print(
                    f"[{index}/{len(candidates)}] "
                    f"{rid} | {title} | "
                    f"{result['status']}",
                    flush=True,
                )

            except requests.RequestException:
                counts["request_failed"] += 1
                print("Network failure. Stopping batch.")
                break

            except ValueError:
                counts["validation_failed"] += 1

                print(
                    f"[{index}] Recording {rid}: rejected",
                    flush=True,
                )

            finally:
                time.sleep(1)

    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--manifest",
        type=Path,
        default=(
            Path.home()
            / "mce_datasets/lyrics_research/album_plan.json"
        ),
    )

    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    if not 1 <= args.limit <= 1000:
        parser.error("Batch limit must be 1-1000")

    if args.apply and args.review is None:
        parser.error("--apply requires --review")

    if args.apply:
        review, reviewed_at = load_review(args.review)

    recording_ids = load_manifest(args.manifest)

    available = load_candidates(recording_ids)
    candidates = available[:args.limit]

    print("\nTARGETED ALBUM LYRICAL ACQUISITION")
    print("=" * 70)

    print("Mode:", "APPLY" if args.apply else "DRY RUN")

    print(f"Manifest recordings:    {len(recording_ids):,}")
    print(f"Currently available:    {len(available):,}")
    print(f"Unavailable or stored:  {len(recording_ids)-len(available):,}")
    print(f"Selected batch:         {len(candidates):,}")

    if not args.apply:
        print("DATABASE MODIFICATIONS: 0")
        print("EXTERNAL API REQUESTS: 0")
        return

    counts = acquire(
        candidates,
        review,
        reviewed_at,
    )

    print("\nACQUISITION SUMMARY")
    print("=" * 70)

    for key, value in sorted(counts.items()):
        print(f"{key:<35} {value:>10,}")

    if counts.get("server_stop") or counts.get("request_failed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
