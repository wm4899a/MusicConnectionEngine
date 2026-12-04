"""Plan targeted album-level lyrical acquisition."""

import argparse
import json
import math

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from database.connection import get_connection

from ml.album_semantic_loader import (
    select_editions,
    prepare_recordings,
    MODEL_ID,
    MODEL_REVISION,
    PROCESSOR_VERSION,
    DIMENSIONS,
    MAX_TOKENS,
)


def build_plan(
    album_recordings,
    supported,
    available,
    *,
    target=200,
    budget=1000,
):
    """Select feasible albums within a unique-recording budget."""

    if target < 1 or budget < 1:
        raise ValueError("Target and budget must be positive")

    supported = set(supported)
    available = set(available) - supported

    options = []

    for aid, recordings in album_recordings.items():
        tracks = set(recordings)
        total = len(tracks)

        if total < 3:
            continue

        existing = len(tracks & supported)
        candidates = tracks & available

        required = max(3, math.ceil(total * 0.5))
        deficit = max(0, required - existing)

        if not deficit or len(candidates) < deficit:
            continue

        options.append({
            "album_id": aid,
            "total_recordings": total,
            "existing": existing,
            "required": required,
            "deficit": deficit,
            "candidate_recording_ids": sorted(candidates),
        })

    options.sort(
        key=lambda row: (
            row["deficit"],
            -row["existing"],
            -len(row["candidate_recording_ids"]),
            row["album_id"],
        )
    )

    selected = []
    requests = set()
    request_order = []

    for row in options:
        candidates = set(row["candidate_recording_ids"])
        additional = candidates - requests

        if len(requests) + len(additional) > budget:
            continue

        request_order.extend(sorted(additional))
        requests.update(additional)

        selected.append({
            **row,
            "additional_unique_requests": len(additional),
        })

        if len(selected) >= target:
            break

    return {
        "target_albums": target,
        "request_budget": budget,
        "feasible_albums": len(options),
        "selected_albums": selected,
        "recording_ids": request_order,
        "minimum_candidate_associations": sum(
            row["deficit"] for row in selected
        ),
        "available_candidate_associations": sum(
            len(row["candidate_recording_ids"])
            for row in selected
        ),
    }


def load_evidence():
    """Read all planning inputs from one consistent snapshot."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SET TRANSACTION
                ISOLATION LEVEL REPEATABLE READ,
                READ ONLY
            """)

            cur.execute("""
                SELECT
                    ar.album_id,
                    ar.release_id,
                    ar.musicbrainz_id,
                    ar.release_date_raw
                FROM album_releases ar
                JOIN release_recordings rr
                    USING (release_id)
                WHERE LOWER(ar.status) = 'official'
                  AND ar.track_count > 0
                GROUP BY ar.release_id
                HAVING COUNT(*) = ar.track_count
            """)

            editions = select_editions(cur.fetchall())

            release_to_album = {
                rid: aid for aid, rid in editions.items()
            }

            recordings = defaultdict(set)

            cur.execute("""
                SELECT DISTINCT release_id, recording_id
                FROM release_recordings
                WHERE release_id = ANY(%s)
            """, (list(release_to_album),))

            for release_id, recording_id in cur:
                recordings[release_to_album[release_id]].add(
                    recording_id
                )

            cur.execute("""
                SELECT
                    rl.recording_id,
                    rl.lyrics_text,
                    rl.content_sha256,
                    sp.song_embedding
                FROM recording_lyrics rl
                LEFT JOIN lyric_semantic_profiles sp
                    ON sp.lyric_id = rl.lyric_id
                   AND sp.content_sha256 = rl.content_sha256
                   AND sp.model_name = %s
                   AND sp.model_revision = %s
                   AND sp.processor_version = %s
                   AND sp.embedding_dimensions = %s
                   AND sp.max_tokens = %s
                WHERE rl.identity_status = 'approved'
                  AND rl.rights_status = 'verified'
                  AND rl.storage_permitted
                  AND rl.analysis_permitted
                  AND rl.lyrics_text IS NOT NULL
                ORDER BY rl.recording_id, rl.lyric_id
            """, (
                MODEL_ID,
                MODEL_REVISION,
                PROCESSOR_VERSION,
                DIMENSIONS,
                MAX_TOKENS,
            ))

            index, diagnostics = prepare_recordings(cur)

            supported = (
                set(index.recording_ids)
                if index is not None else set()
            )

            cur.execute("""
                SELECT l.recording_id
                FROM recording_lyrics l
                JOIN recordings r USING (recording_id)
                WHERE l.source_name = 'LRCLIB'
                  AND l.source_version = '2025-03-19'
                  AND l.identity_status = 'candidate'
                  AND r.length_ms > 0
                  AND NOT EXISTS (
                      SELECT 1
                      FROM recording_lyrics existing
                      WHERE existing.recording_id = l.recording_id
                        AND existing.lyrics_text IS NOT NULL
                  )
                GROUP BY l.recording_id
                HAVING COUNT(DISTINCT l.source_record_id) = 1
            """)

            available = {
                row[0] for row in cur.fetchall()
            }

        conn.rollback()

    return recordings, supported, available, diagnostics


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--target", type=int, default=200)
    parser.add_argument("--budget", type=int, default=1000)

    parser.add_argument(
        "--output",
        type=Path,
        default=(
            Path.home()
            / "mce_datasets/lyrics_research/album_plan.json"
        ),
    )

    args = parser.parse_args()

    recordings, supported, available, diagnostics = (
        load_evidence()
    )

    plan = build_plan(
        recordings,
        supported,
        available,
        target=args.target,
        budget=args.budget,
    )

    plan["generated_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    plan["embedding_diagnostics"] = diagnostics

    args.output.parent.mkdir(parents=True, exist_ok=True)

    temporary = args.output.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(plan, indent=2),
        encoding="utf-8",
    )

    temporary.replace(args.output)

    selected = plan["selected_albums"]
    requests = plan["recording_ids"]

    print("\nALBUM LYRICAL ACQUISITION PLAN")
    print("=" * 70)

    print(f"Supported recordings:       {len(supported):,}")
    print(f"Available candidates:       {len(available):,}")
    print(f"Feasible albums:            {plan['feasible_albums']:,}")
    print(f"Selected albums:            {len(selected):,}")
    print(f"Unique planned requests:    {len(requests):,}")

    print(
        "Minimum lyric associations: "
        f"{plan['minimum_candidate_associations']:,}"
    )

    print(
        "Available associations:     "
        f"{plan['available_candidate_associations']:,}"
    )

    print(f"Unused request budget:      {args.budget - len(requests):,}")

    print("\nSELECTED ALBUM STATISTICS")

    if selected:
        print(
            "Mean recordings per album: "
            f"{sum(r['total_recordings'] for r in selected) / len(selected):.2f}"
        )

        print(
            "Mean additional lyrics required: "
            f"{sum(r['deficit'] for r in selected) / len(selected):.2f}"
        )

    print(f"\nManifest: {args.output}")
    print("DATABASE MODIFICATIONS: 0")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    main()
