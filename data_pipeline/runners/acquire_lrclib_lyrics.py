"""Acquire recording-specific LRCLIB lyrics for local research."""

import argparse
import hashlib
import json
import math
import time
import unicodedata

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests

from database.connection import get_connection
from data_pipeline.runners.lyrics_acquisition_checkpoint import (
    AcquisitionCheckpoint,
)
from data_pipeline.runners.import_recording_lyrics import (
    import_lyrics,
)


def normalize(text):

    if not isinstance(text, str):
        return ""

    return " ".join(
        unicodedata.normalize("NFC", text).lower().split()
    )


def load_candidates(limit, excluded_ids=()):

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                WITH candidates AS (
                    SELECT
                        l.recording_id,
                        l.source_record_id,
                        l.identity_evidence,
                        r.title,
                        r.length_ms,
                        ROW_NUMBER() OVER (
                            PARTITION BY
                                l.identity_evidence->>'artist_key'
                            ORDER BY MD5(l.recording_id::text)
                        ) AS artist_rank
                    FROM recording_lyrics l
                    JOIN recordings r
                        ON r.recording_id = l.recording_id
                    WHERE l.source_name = 'LRCLIB'
                      AND l.source_version = '2025-03-19'
                      AND l.identity_status = 'candidate'
                      AND r.length_ms > 0
                      AND NOT (
                          l.source_record_id = ANY(%s::text[])
                      )
                      AND NOT EXISTS (
                          SELECT 1
                          FROM recording_lyrics existing
                          WHERE existing.recording_id = l.recording_id
                            AND existing.lyrics_text IS NOT NULL
                      )
                )
                SELECT recording_id, source_record_id,
                       identity_evidence, title, length_ms
                FROM candidates
                ORDER BY artist_rank, MD5(recording_id::text)
                LIMIT %s
            """, (list(excluded_ids), limit))

            rows = cur.fetchall()

        conn.rollback()

    return rows


def validate_response(candidate, data):

    rid, source_id, evidence, title, length_ms = candidate

    if data.get("id") != int(source_id):
        raise ValueError("source_identity_mismatch")

    for field, key in (
        ("trackName", "track_key"),
        ("artistName", "artist_key"),
        ("albumName", "album_key"),
    ):

        if not normalize(data.get(field)):
            raise ValueError("missing_source_metadata")

        if normalize(data[field]) != evidence.get(key):
            raise ValueError(f"{field}_mismatch")

    if normalize(title) != normalize(data["trackName"]):
        raise ValueError("catalog_title_mismatch")

    duration = data.get("duration")

    if (
        type(duration) not in (int, float)
        or not math.isfinite(duration)
        or abs(duration - length_ms / 1000) > 2
    ):
        raise ValueError("duration_mismatch")

    if data.get("instrumental") is not False:
        raise ValueError("instrumental_or_unknown")

    text = data.get("plainLyrics")

    if (
        not isinstance(text, str)
        or not text.strip()
        or "\x00" in text
    ):
        raise ValueError("missing_or_invalid_text")

    return text


def load_review(path):

    review = json.loads(path.read_text())

    if review.get("scope") != "private_academic_research":
        raise ValueError("Invalid research scope")

    if review.get("review_completed") is not True:
        raise ValueError("Research-use review required")

    for key in ("reviewed_by", "rights_basis"):

        if not isinstance(review.get(key), str) \
                or not review[key].strip():
            raise ValueError(f"Missing {key}")

    if review.get("storage_permitted") is not True:
        raise ValueError("Storage permission required")

    if review.get("analysis_permitted") is not True:
        raise ValueError("Analysis permission required")

    timestamp = datetime.fromisoformat(
        review["rights_reviewed_at"]
    )

    if timestamp.utcoffset() is None:
        raise ValueError("Review timestamp requires timezone")

    return review, timestamp


def build_record(candidate, text, review, reviewed_at):

    rid, source_id, evidence, title, length_ms = candidate

    fingerprint = hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()

    return {
        "recording_id": rid,
        "source_name": "LRCLIB",
        "source_record_id": str(source_id),
        "source_version": f"api-sha256-{fingerprint}",
        "source_url": f"https://lrclib.net/api/get/{source_id}",
        "lyrics_text": text,
        "language_code": "und",
        "content_sha256": fingerprint,
        "identity_status": "approved",
        "identity_evidence": {
            **evidence,
            "verification_method": "live_exact_metadata_match",
            "reviewed_by": "automated_identity_validator",
            "transcription_manually_verified": False,
            "research_scope": "private_academic_research",
        },
        "rights_status": "verified",
        "rights_basis": review["rights_basis"],
        "rights_reviewed_at": reviewed_at,
        "storage_permitted": True,
        "analysis_permitted": True,
        "display_permitted": review.get("display_permitted") is True,
        "retrieved_at": datetime.now(timezone.utc),
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--review", type=Path)
    parser.add_argument("--checkpoint", type=Path)

    args = parser.parse_args()

    if not 1 <= args.limit <= 1000:
        parser.error("Batch limit must be 1-1000")

    if args.apply and args.review is None:
        parser.error("--apply requires --review")

    if args.apply:
        review, reviewed_at = load_review(args.review)

    if args.checkpoint and not args.apply:
        parser.error("--checkpoint requires --apply")

    checkpoint = (
        AcquisitionCheckpoint(args.checkpoint)
        if args.checkpoint else None
    )

    excluded_ids = (
        checkpoint.excluded_ids() if checkpoint else []
    )

    candidates = load_candidates(args.limit, excluded_ids)

    print("Previously deferred candidates:", len(excluded_ids))
    counts = Counter()
    retry_after = None

    print("\nLRCLIB LYRICS ACQUISITION")
    print("=" * 75)
    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("Selected recordings:", len(candidates))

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

                counts["requests"] += 1

                response = session.get(
                    f"https://lrclib.net/api/get/{int(source_id)}",
                    timeout=30,
                    allow_redirects=False,
                )

                if (
                    response.status_code == 429
                    or 500 <= response.status_code < 600
                ):

                    counts["throttled"] += 1
                    retry_after = response.headers.get("Retry-After")

                    print("Server throttled or unavailable.")
                    print("Retry-After:",
                          response.headers.get("Retry-After"))
                    print("Stopping batch.")
                    break

                if response.status_code != 200:

                    counts[f"http_{response.status_code}"] += 1

                    if checkpoint and response.status_code in (404, 410):
                        checkpoint.defer(
                            source_id, rid,
                            f"http_{response.status_code}"
                        )

                    if response.status_code not in (404, 410):
                        counts["fatal_http_error"] += 1
                        print("Unexpected HTTP status:", response.status_code)
                        break

                    continue

                data = response.json()

                try:
                    text = validate_response(candidate, data)
                except ValueError as exc:
                    counts["validation_failed"] += 1

                    if checkpoint:
                        checkpoint.defer(source_id, rid, str(exc))

                    print(
                        f"[{index}] Recording {rid}: {exc}",
                        flush=True,
                    )
                    continue

                counts["validated"] += 1

                status = "validated_only"

                if args.apply:

                    record = build_record(
                        candidate,
                        text,
                        review,
                        reviewed_at,
                    )

                    result = import_lyrics(record, apply=True)

                    status = result["status"]
                    counts[status] += 1

                print(
                    f"[{index}/{len(candidates)}] "
                    f"{rid} | {title} | "
                    f"{len(text)} characters | {status}",
                    flush=True,
                )

            except ValueError as exc:

                counts["processing_failed"] += 1

                print(
                    f"[{index}] Recording {rid}: "
                    f"processing or import failed: {exc}"
                )

            except requests.RequestException:

                counts["request_failed"] += 1
                break

            finally:
                time.sleep(1)

    print("\nACQUISITION SUMMARY")
    print("=" * 75)

    for key, value in sorted(counts.items()):
        print(f"{key:<35} {value:>10,}")

    print("DISPLAY SCOPE: PRIVATE ACADEMIC APPLICATION")
    print("LRCLIB ACQUISITION COMPLETE")

    print("ACQUISITION_RESULT_JSON:", json.dumps({
        "selected": len(candidates),
        "counts": dict(counts),
        "retry_after": retry_after,
    }), flush=True)

    if counts["processing_failed"] or counts["fatal_http_error"]:
        raise SystemExit(1)

    if counts["throttled"] or counts["request_failed"]:
        raise SystemExit(75)



if __name__ == "__main__":
    main()
