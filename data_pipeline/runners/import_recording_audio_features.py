"""Transactionally import recovered AcousticBrainz features."""

import argparse
import csv
import math

from collections import Counter
from uuid import UUID

from database.connection import get_connection

from data_pipeline.runners.recover_audio_features import (
    ROOT,
    FEATURE_GROUPS,
    valid_bpm,
)


INPUT = ROOT / "matched_recording_features.csv"

FIELDS = [
    field
    for fields in FEATURE_GROUPS.values()
    for field in fields
]

TEXT_FIELDS = {"key_key", "key_scale"}

COLUMNS = ["recording_id", *FIELDS]

PROVENANCE = [
    "source_name",
    "source_snapshot",
    "submission_offset",
]

BATCH_SIZE = 500


def parse_numeric(value):
    try:
        number = float(value)

        if math.isfinite(number):
            return number

    except (TypeError, ValueError):
        pass

    return None


def parse_record(row, counts):
    recording_id = int(row["recording_id"])
    mbid = str(UUID(row["musicbrainz_id"]))

    if recording_id <= 0:
        raise ValueError("Invalid recording ID")

    values = []

    for field in FIELDS:
        raw = row[field]

        if field == "bpm":
            value = valid_bpm(raw)

        elif field in TEXT_FIELDS:
            value = raw.strip() or None

            if value and field == "key_scale":
                value = value.lower()

        else:
            value = parse_numeric(raw)

        if value is None and raw.strip():
            counts[f"invalid_{field}"] += 1

        values.append(value)

    return (recording_id, *values, mbid)


def insert_batch(cur, batch):
    columns = ", ".join(
        [*COLUMNS, "musicbrainz_id"]
    )

    placeholder = "(" + ", ".join(
        ["%s"] * len(batch[0])
    ) + ")"

    placeholders = ", ".join(
        [placeholder] * len(batch)
    )

    parameters = [
        value
        for row in batch
        for value in row
    ]

    cur.execute(
        f"""
        INSERT INTO audio_stage ({columns})
        VALUES {placeholders}
        """,
        parameters,
    )


def load_stage(cur, path):
    counts = Counter()

    with path.open(
        encoding="utf-8", newline=""
    ) as file:

        reader = csv.DictReader(file)

        required = {
            *COLUMNS,
            "musicbrainz_id",
        }

        header = reader.fieldnames or []

        if (
            set(header) != required
            or len(header) != len(required)
        ):
            raise ValueError("Unexpected CSV columns")

        batch = []

        for row in reader:
            if None in row or any(
                value is None for value in row.values()
            ):
                raise ValueError("Malformed CSV record")

            batch.append(
                parse_record(row, counts)
            )

            counts["source_records"] += 1

            if len(batch) >= BATCH_SIZE:
                insert_batch(cur, batch)
                batch.clear()

        if batch:
            insert_batch(cur, batch)

    if not counts["source_records"]:
        raise RuntimeError("Empty audio feature source")

    return counts


def run(apply=False):
    print("RECORDING AUDIO FEATURE IMPORT")
    print("=" * 70)
    print("Mode:", "APPLY" if apply else "DRY RUN")

    with get_connection() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TEMP TABLE audio_stage
                    (LIKE recording_audio_features
                        INCLUDING DEFAULTS)
                    ON COMMIT DROP
                """)

                cur.execute("""
                    ALTER TABLE audio_stage
                    ADD COLUMN musicbrainz_id UUID NOT NULL,
                    ADD PRIMARY KEY (recording_id)
                """)

                counts = load_stage(cur, INPUT)

                cur.execute("""
                    SELECT COUNT(*)
                    FROM audio_stage s
                    LEFT JOIN recordings r
                        ON r.recording_id = s.recording_id
                        AND r.musicbrainz_id = s.musicbrainz_id
                    WHERE r.recording_id IS NULL
                """)

                if cur.fetchone()[0]:
                    raise RuntimeError(
                        "Recording identity mismatch"
                    )

                print("PASS: All recording identities match")

                cur.execute("""
                    SELECT COUNT(*)
                    FROM recording_audio_features
                """)

                before = cur.fetchone()[0]

                columns = ", ".join(
                    COLUMNS + PROVENANCE
                )

                cur.execute(f"""
                    INSERT INTO recording_audio_features (
                        {columns}
                    )
                    SELECT {columns}
                    FROM audio_stage
                    ON CONFLICT (recording_id) DO NOTHING
                """)

                inserted = cur.rowcount

                compare = " OR ".join(
                    f"f.{field} IS DISTINCT FROM s.{field}"
                    for field in FIELDS + PROVENANCE
                )

                cur.execute(f"""
                    SELECT COUNT(*)
                    FROM audio_stage s
                    LEFT JOIN recording_audio_features f
                        ON f.recording_id = s.recording_id
                    WHERE f.recording_id IS NULL
                        OR ({compare})
                """)

                if cur.fetchone()[0]:
                    raise RuntimeError(
                        "Stored audio feature conflict"
                    )

                cur.execute("""
                    SELECT COUNT(*), COUNT(bpm)
                    FROM recording_audio_features
                """)

                total, valid_bpms = cur.fetchone()

                if total != before + inserted:
                    raise RuntimeError(
                        "Insertion reconciliation failed"
                    )

                print("\nIMPORT SUMMARY")

                for key, value in sorted(counts.items()):
                    print(f"{key:40s} {value:,}")

                print(f"Previously stored: {before:,}")
                print(f"New records:       {inserted:,}")
                print(f"Total records:     {total:,}")
                print(f"Valid BPM records: {valid_bpms:,}")

                print("PASS: All audio features reconciled")

            if apply:
                conn.commit()
                print("PASS: Audio features committed")
            else:
                conn.rollback()
                print("PASS: Dry run rolled back")

        except Exception:
            conn.rollback()
            raise

    print(
        f"DATABASE MODIFICATIONS: "
        f"{inserted if apply else 0:,}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    run(apply=args.apply)


if __name__ == "__main__":
    main()