"""Import conservative LRCLIB recording identity candidates."""

import argparse
import json
import math
from pathlib import Path

import duckdb

from database.connection import get_connection


SOURCE_NAME = "LRCLIB"
SOURCE_VERSION = "2025-03-19"

DEFAULT_PATH = (
    Path.home()
    / "mce_datasets/lrclib-20250319/matching"
    / "candidates_031_partitions.parquet"
)


def prepare_candidate(row):

    (
        recording_id,
        lrclib_id,
        track,
        artist,
        album,
        catalog_duration,
        source_duration,
        difference,
        has_wasabi,
        plain,
        synced,
        instrumental,
        candidate_count,
        recording_count,
    ) = row

    if recording_id <= 0 or lrclib_id <= 0:
        raise ValueError("Invalid identity")

    if candidate_count != 1 or recording_count != 1:
        raise ValueError("Ambiguous identity")

    if not all(
        isinstance(value, str) and value.strip()
        for value in (track, artist, album)
    ):
        raise ValueError("Incomplete metadata")

    if not all(
        math.isfinite(value)
        for value in (
            catalog_duration,
            source_duration,
            difference,
        )
    ):
        raise ValueError("Nonfinite duration")

    if (
        catalog_duration <= 0
        or source_duration <= 0
        or not 0 <= difference <= 2
        or not math.isclose(
            difference,
            abs(catalog_duration - source_duration),
            abs_tol=1e-6,
        )
    ):
        raise ValueError("Invalid duration evidence")

    if (
        instrumental != 0
        or plain not in (0, 1)
        or synced not in (0, 1)
        or not (plain or synced)
    ):
        raise ValueError("No supported lyrics availability")

    evidence = {
        "dataset": "ernestchu/lrclib-20250319",
        "matching_method": "exact_normalized_metadata",
        "identity_basis": "album_artist_proxy",
        "track_key": track,
        "artist_key": artist,
        "album_key": album,
        "catalog_duration": catalog_duration,
        "source_duration": source_duration,
        "duration_difference": difference,
        "candidate_count": candidate_count,
        "recording_count": recording_count,
        "has_wasabi": bool(has_wasabi),
        "has_plain_lyrics": bool(plain),
        "has_synced_lyrics": bool(synced),
    }

    return (
        recording_id,
        str(lrclib_id),
        f"https://lrclib.net/api/get/{lrclib_id}",
        json.dumps(evidence, allow_nan=False),
    )


def load_candidates(path):

    manifest = json.loads(
        path.with_suffix(".json").read_text()
    )

    if (
        manifest["source"]
        != "ernestchu/lrclib-20250319"
        or manifest["approval_status"] != "candidate_only"
        or manifest["duration_tolerance_seconds"] != 2
        or manifest["identity_basis"] != "album_artist_proxy"
    ):
        raise ValueError("Unexpected source manifest")

    con = duckdb.connect()

    try:
        rows = con.execute("""
            SELECT DISTINCT
                recording_id,
                lrclib_id,
                track_key,
                artist_key,
                album_key,
                catalog_duration,
                source_duration,
                duration_difference,
                has_wasabi,
                has_plain_lyrics,
                has_synced_lyrics,
                instrumental,
                candidate_count,
                recording_count
            FROM read_parquet(?)
            WHERE review_status = 'unique_lyrics_candidate'
            ORDER BY recording_id, lrclib_id
        """, [str(path)]).fetchall()

    finally:
        con.close()

    candidates = [prepare_candidate(row) for row in rows]

    count = len(candidates)

    if count != manifest["unique_lyrics_candidates"]:
        raise ValueError("Manifest count mismatch")

    if len({row[0] for row in candidates}) != count:
        raise ValueError("Duplicate recording identity")

    if len({row[1] for row in candidates}) != count:
        raise ValueError("Reused LRCLIB identity")

    return candidates


def import_candidates(candidates, *, apply=False):

    inserted = 0
    existing = 0

    with get_connection() as conn:

        try:
            with conn.cursor() as cur:

                if not apply:
                    cur.execute("SET TRANSACTION READ ONLY")

                for offset in range(0, len(candidates), 5000):

                    batch = candidates[offset:offset + 5000]

                    recording_ids, source_ids, urls, evidence = [
                        list(column) for column in zip(*batch)
                    ]

                    cur.execute("""
                        SELECT COUNT(*)
                        FROM recordings
                        WHERE recording_id = ANY(%s::bigint[])
                    """, (recording_ids,))

                    if cur.fetchone()[0] != len(batch):
                        raise ValueError(
                            "Missing catalog recording identity"
                        )

                    cur.execute("""
                        SELECT COUNT(*)
                        FROM recording_lyrics l
                        JOIN UNNEST(
                            %s::bigint[],
                            %s::text[]
                        ) AS c(recording_id, source_record_id)
                          ON l.recording_id = c.recording_id
                         AND l.source_record_id = c.source_record_id
                        WHERE l.source_name = %s
                          AND l.source_version = %s
                    """, (
                        recording_ids,
                        source_ids,
                        SOURCE_NAME,
                        SOURCE_VERSION,
                    ))

                    already_present = cur.fetchone()[0]
                    existing += already_present

                    if not apply:
                        continue

                    cur.execute("""
                        INSERT INTO recording_lyrics (
                            recording_id,
                            source_name,
                            source_record_id,
                            source_version,
                            source_url,
                            identity_evidence
                        )
                        SELECT
                            c.recording_id,
                            %s,
                            c.source_record_id,
                            %s,
                            c.source_url,
                            c.evidence::jsonb
                        FROM UNNEST(
                            %s::bigint[],
                            %s::text[],
                            %s::text[],
                            %s::text[]
                        ) AS c(
                            recording_id,
                            source_record_id,
                            source_url,
                            evidence
                        )
                        ON CONFLICT (
                            recording_id,
                            source_name,
                            source_record_id,
                            source_version
                        )
                        DO NOTHING
                        RETURNING lyric_id
                    """, (
                        SOURCE_NAME,
                        SOURCE_VERSION,
                        recording_ids,
                        source_ids,
                        urls,
                        evidence,
                    ))

                    batch_inserted = len(cur.fetchall())

                    if batch_inserted != len(batch) - already_present:
                        raise RuntimeError(
                            "Unexpected insertion count"
                        )

                    inserted += batch_inserted

                    print(
                        f"Processed "
                        f"{offset + len(batch):,}"
                        f"/{len(candidates):,}",
                        flush=True,
                    )

            if apply:
                conn.commit()
            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    return {
        "candidates": len(candidates),
        "existing": existing,
        "pending": len(candidates) - existing,
        "inserted": inserted,
    }


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--path", type=Path, default=DEFAULT_PATH
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    candidates = load_candidates(args.path)

    result = import_candidates(
        candidates, apply=args.apply
    )

    print("\nLRCLIB IDENTITY IMPORT")
    print("=" * 65)

    print("Mode:", "APPLY" if args.apply else "DRY RUN")

    for key, value in result.items():
        print(f"{key:<25} {value:>12,}")

    print("LYRICAL TEXT ACQUIRED: 0")
    print("IDENTITIES AUTOMATICALLY APPROVED: 0")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    main()
