"""Recover AcousticBrainz audio features for database recordings."""

import csv
import math
import subprocess
import tarfile

from pathlib import Path
from collections import defaultdict, Counter
from statistics import median

from database.connection import get_connection


ROOT = Path.home() / "AcousticBrainzBulk"

FEATURE_GROUPS = {
    "rhythm": [
        "bpm",
        "bpm_histogram_first_peak_bpm_mean",
        "bpm_histogram_second_peak_bpm_mean",
        "danceability",
        "onset_rate",
    ],
    "tonal": [
        "key_key",
        "key_scale",
        "tuning_frequency",
        "tuning_equal_tempered_deviation",
    ],
    "lowlevel": [
        "average_loudness",
        "dynamic_complexity",
    ],
}


def register_submission(records, conflicts, mbid, values):
    """Deduplicate identical submissions and defer conflicts."""

    if mbid in conflicts:
        return "previously_conflicted"

    if mbid not in records:
        records[mbid] = values
        return "accepted"

    if records[mbid] == values:
        return "identical_duplicate"

    del records[mbid]
    conflicts.add(mbid)

    return "conflicting_duplicate"


def load_database():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT recording_id, musicbrainz_id
                FROM recordings
                WHERE musicbrainz_id IS NOT NULL
            """)

            recordings = {
                str(mbid): recording_id
                for recording_id, mbid in cur.fetchall()
            }

            cur.execute("""
                SELECT DISTINCT ar.album_id, rr.recording_id
                FROM album_releases ar
                JOIN release_recordings rr
                    ON rr.release_id = ar.release_id
                JOIN recordings r
                    ON r.recording_id = rr.recording_id
                WHERE r.musicbrainz_id IS NOT NULL
            """)

            album_recordings = defaultdict(set)

            for album_id, recording_id in cur.fetchall():
                album_recordings[album_id].add(recording_id)

            cur.execute("SELECT album_id, title FROM albums")
            albums = dict(cur.fetchall())

    return recordings, album_recordings, albums


def recover_group(kind, fields, recordings):
    archive = ROOT / (
        f"acousticbrainz-lowlevel-features-"
        f"20220623-{kind}.tar.zst"
    )

    records = {}
    conflicts = set()
    counts = Counter()
    csv_found = False

    print(f"\nPROCESSING {kind.upper()}", flush=True)

    with subprocess.Popen(
        ["zstd", "-dc", str(archive)],
        stdout=subprocess.PIPE,
    ) as process:

        with tarfile.open(
            fileobj=process.stdout,
            mode="r|",
        ) as tar:

            for member in tar:
                if not member.isfile():
                    continue

                if not member.name.endswith(".csv"):
                    continue

                csv_found = True

                with tar.extractfile(member) as stream:
                    reader = csv.reader(
                        line.decode("utf-8")
                        for line in stream
                    )

                    header = next(reader)

                    required = {
                        "mbid",
                        "submission_offset",
                        *fields,
                    }

                    missing = required - set(header)

                    if missing:
                        raise RuntimeError(
                            f"Missing columns: {missing}"
                        )

                    mbid_index = header.index("mbid")
                    offset_index = header.index(
                        "submission_offset"
                    )

                    indices = [
                        header.index(field)
                        for field in fields
                    ]

                    for row in reader:
                        if not row:
                            continue

                        counts["scanned"] += 1

                        if len(row) != len(header):
                            raise RuntimeError(
                                "Invalid CSV column count"
                            )

                        mbid = row[mbid_index]

                        if (
                            mbid in recordings
                            and row[offset_index] == "0"
                        ):
                            values = tuple(
                                row[index]
                                for index in indices
                            )

                            status = register_submission(
                                records,
                                conflicts,
                                mbid,
                                values,
                            )

                            counts[status] += 1

                        if counts["scanned"] % 5_000_000 == 0:
                            print(
                                f"  Scanned: {counts['scanned']:,}"
                                f" | Matched: {len(records):,}"
                                f" | Conflicts: {len(conflicts):,}",
                                flush=True,
                            )

        while process.stdout.read(1024 * 1024):
            pass

        if process.wait() != 0:
            raise RuntimeError("Decompression failed")

    if not csv_found:
        raise RuntimeError(f"No CSV found in {archive}")

    print("\nSOURCE RECONCILIATION")

    for status, count in sorted(counts.items()):
        print(f"{status:35s} {count:,}")

    print(f"Unique matched recordings: {len(records):,}")
    print(f"Conflicting recordings: {len(conflicts):,}")

    return records, conflicts


def valid_bpm(value):
    try:
        value = float(value)

        if math.isfinite(value) and 20 <= value <= 400:
            return value

    except (ValueError, TypeError):
        pass

    return None


def main():
    recordings, album_recordings, albums = load_database()

    print("ACOUSTIC FEATURE RECOVERY")
    print("=" * 70)
    print(f"Target recordings: {len(recordings):,}")
    print(f"Total albums: {len(albums):,}")

    matched = defaultdict(dict)
    all_conflicts = set()

    for kind, fields in FEATURE_GROUPS.items():
        records, conflicts = recover_group(
            kind, fields, recordings
        )

        all_conflicts.update(conflicts)

        for mbid, values in records.items():
            matched[mbid].update(
                dict(zip(fields, values))
            )

    # Avoid combining potentially ambiguous submissions
    # across the three feature groups.
    for mbid in all_conflicts:
        matched.pop(mbid, None)

    all_fields = [
        field
        for fields in FEATURE_GROUPS.values()
        for field in fields
    ]

    output = ROOT / "matched_recording_features.csv"
    temporary = output.with_suffix(".csv.tmp")

    assert set(matched).issubset(recordings)
    assert not set(matched).intersection(all_conflicts)

    with temporary.open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "recording_id",
                "musicbrainz_id",
                *all_fields,
            ],
        )

        writer.writeheader()

        for mbid, features in sorted(matched.items()):
            writer.writerow({
                "recording_id": recordings[mbid],
                "musicbrainz_id": mbid,
                **features,
            })

    temporary.replace(output)

    print("\nRECORDING FEATURE COVERAGE")
    print("=" * 70)

    for field in all_fields:
        count = sum(
            bool(row.get(field))
            for row in matched.values()
        )

        print(
            f"{field:45s} "
            f"{count:>8,} "
            f"({100*count/len(recordings):.2f}%)"
        )

    recording_bpms = {}

    for mbid, features in matched.items():
        bpm = valid_bpm(features.get("bpm"))

        if bpm is not None:
            recording_bpms[recordings[mbid]] = bpm

    album_bpms = {}

    for album_id, recording_ids in album_recordings.items():
        values = [
            recording_bpms[recording_id]
            for recording_id in recording_ids
            if recording_id in recording_bpms
        ]

        if values:
            album_bpms[album_id] = values

    print("\nALBUM AUDIO FEATURE COVERAGE")
    print("=" * 70)

    print(f"Albums with BPM: {len(album_bpms):,}")

    substantial_coverage = sum(
        len(values) / len(album_recordings[album_id]) >= 0.5
        for album_id, values in album_bpms.items()
    )

    print(
        "Albums with at least 50% BPM coverage:",
        f"{substantial_coverage:,}",
    )

    print(
        f"Album BPM coverage: "
        f"{100*len(album_bpms)/len(albums):.2f}%"
    )

    print("\nEXAMPLE ALBUM TEMPO PROFILES")
    print("=" * 70)

    examples = {
        "another green world",
        "amarok",
        "kind of blue",
        "head hunters",
        "remain in light",
        "vespertine",
        "discovery",
        "blue",
        "a love supreme",
    }

    for album_id, title in albums.items():
        if title.casefold() not in examples:
            continue

        values = album_bpms.get(album_id, [])

        if values:
            print(
                f"{title} [{album_id}]: "
                f"median={median(values):.1f} BPM | "
                f"range={min(values):.1f}-{max(values):.1f} | "
                f"recordings={len(values)}/"
                f"{len(album_recordings[album_id])}"
            )
        else:
            print(f"{title} [{album_id}]: No BPM data")

    print("\nFINAL RECOVERY SUMMARY")
    print("=" * 70)
    print(f"Matched recordings: {len(matched):,}")
    print(f"Valid BPM recordings: {len(recording_bpms):,}")
    print(f"Excluded conflicts: {len(all_conflicts):,}")
    print(f"Output: {output}")
    print(f"Output size: {output.stat().st_size / 1024**2:.2f} MB")

    print("\nPASS: All recording identities resolved")
    print("PASS: Conflicting submissions excluded")
    print("DATABASE MODIFICATIONS: 0")
    print("AUDIO FEATURE RECOVERY COMPLETE")


if __name__ == "__main__":
    main()