
"""Import album and track metadata from MusicBrainz schema 31."""

import argparse
import csv
import re
import time

from collections import defaultdict, Counter
from pathlib import Path

from database.connection import get_connection
from data_pipeline.album_metadata.enrichment import enrich_album


DEFAULT_ROOT = Path.home() / "MusicBrainzBulk"

COLUMN_COUNTS = {
    "release_group": 8,
    "release": 14,
    "release_country": 5,
    "release_unknown_country": 4,
    "release_status": 6,
    "medium": 9,
    "medium_format": 8,
    "track": 12,
    "recording": 9,
    "release_label": 5,
    "label": 16,
    "iso_3166_1": 2,
}

ESCAPES = {
    "t": "\t",
    "n": "\n",
    "r": "\r",
    "b": "\b",
    "f": "\f",
    "v": "\v",
    "\\": "\\",
}


def decode(value):
    """Decode PostgreSQL COPY text values."""

    if value == r"\N":
        return None

    return re.sub(
        r"\\(.)",
        lambda match: ESCAPES.get(
            match.group(1), match.group(1)
        ),
        value,
    )


def rows(root, table):
    """Stream a dump table without loading it into memory."""

    path = root / "mbdump" / table
    started = time.monotonic()

    print(f"\nScanning {table}...", flush=True)

    count = 0

    with path.open(encoding="utf-8") as file:
        for count, line in enumerate(file, 1):
            row = line.rstrip("\n").split("\t")

            if len(row) != COLUMN_COUNTS[table]:
                raise ValueError(
                    f"Unexpected column count: "
                    f"{table}, line {count}"
                )

            yield row

            if count % 5_000_000 == 0:
                print(
                    f"  {count:,} rows scanned",
                    flush=True,
                )

    print(
        f"  Finished: {count:,} rows in "
        f"{time.monotonic() - started:.1f}s",
        flush=True,
    )


def integer(value):
    return None if value == r"\N" else int(value)


def date_value(year, month, day):
    if year == r"\N":
        return None

    result = f"{int(year):04d}"

    if month != r"\N":
        result += f"-{int(month):02d}"

        if day != r"\N":
            result += f"-{int(day):02d}"

    return result


def load_targets(limit=None):
    """Select albums without an existing complete edition."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT a.album_id, a.musicbrainz_id
                FROM albums a
                WHERE a.musicbrainz_id IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1
                      FROM album_releases ar
                      WHERE ar.album_id = a.album_id
                        AND ar.track_count > 0
                        AND ar.track_count = (
                            SELECT COUNT(*)
                            FROM release_recordings rr
                            WHERE rr.release_id = ar.release_id
                        )
                  )
                ORDER BY a.album_id
                LIMIT %s
            """, (limit,))

            return {
                str(mbid): album_id
                for album_id, mbid in cur.fetchall()
            }


def collect_metadata(root, targets):
    """Resolve relevant dump rows into release payloads."""

    timestamp = (root / "TIMESTAMP").read_text().strip()

    # Phase 1: Match local release groups.

    groups = {}

    for row in rows(root, "release_group"):
        if row[1] in targets:
            groups[row[0]] = {
                "album_id": targets[row[1]],
                "mbid": row[1],
            }

    print(f"Matched release groups: {len(groups):,}")

    statuses = {
        row[0]: decode(row[1])
        for row in rows(root, "release_status")
    }

    formats = {
        row[0]: decode(row[1])
        for row in rows(root, "medium_format")
    }

    countries = {
        row[0]: decode(row[1])
        for row in rows(root, "iso_3166_1")
    }

    # Phase 2: Find official editions.

    releases = {}

    for row in rows(root, "release"):
        group = groups.get(row[4])

        if group is None:
            continue

        status = statuses.get(row[5])

        if status != "Official":
            continue

        releases[row[0]] = {
            "id": row[1],
            "title": decode(row[2]),
            "release-group": {"id": group["mbid"]},
            "status": status,
            "date": None,
            "country": None,
            "media": [],
            "label-info": [],
            "_album_id": group["album_id"],
            "_snapshot_timestamp": timestamp,
            "_source": "MusicBrainz bulk export",
        }

    print(f"Official editions found: {len(releases):,}")

    # Phase 3: Resolve release dates and countries.

    def update_date(release, date, country):
        old = release["date"]

        if date and (
            old is None or date < old
        ):
            release["date"] = date
            release["country"] = country

        elif date == old and not release["country"]:
            release["country"] = country

    for row in rows(root, "release_country"):
        release = releases.get(row[0])

        if release is not None:
            update_date(
                release,
                date_value(row[2], row[3], row[4]),
                countries.get(row[1]),
            )

    for row in rows(root, "release_unknown_country"):
        release = releases.get(row[0])

        if release is not None:
            update_date(
                release,
                date_value(row[1], row[2], row[3]),
                None,
            )

    # Phase 4: Find media and expected track counts.

    media = {}

    for row in rows(root, "medium"):
        release = releases.get(row[1])

        if release is None:
            continue

        medium = {
            "position": int(row[2]),
            "format": formats.get(row[3]),
            "track-count": int(row[7]),
            "tracks": [],
            "_id": row[0],
        }

        release["media"].append(medium)
        media[row[0]] = medium

    # Phase 5: Choose one representative edition.

    selected = {}

    def rank(release):
        return (
            release["date"] is None,
            release["date"] or "9999",
            release["id"],
        )

    for release_id, release in releases.items():
        if not release["media"]:
            continue

        if not all(
            m["track-count"] > 0
            for m in release["media"]
        ):
            continue

        album_id = release["_album_id"]

        if (
            album_id not in selected
            or rank(release) < rank(
                releases[selected[album_id]]
            )
        ):
            selected[album_id] = release_id

    releases = {
        rid: releases[rid]
        for rid in selected.values()
    }

    media = {
        medium["_id"]: medium
        for release in releases.values()
        for medium in release["media"]
    }

    print(f"Selected editions: {len(releases):,}")
    print(f"Selected media: {len(media):,}")

    # Phase 6: Extract edition-specific tracks.

    required_recordings = set()

    for row in rows(root, "track"):
        medium = media.get(row[3])

        if medium is None:
            continue

        medium["tracks"].append({
            "id": row[1],
            "position": int(row[4]),
            "number": decode(row[5]),
            "title": decode(row[6]),
            "length": integer(row[8]),
            "is_data_track": row[11] == "t",
            "_recording_id": row[2],
        })

        required_recordings.add(row[2])

    print(
        f"Required recordings: "
        f"{len(required_recordings):,}"
    )

    # Phase 7: Resolve recording identities.

    recordings = {}

    for row in rows(root, "recording"):
        if row[0] not in required_recordings:
            continue

        recordings[row[0]] = {
            "id": row[1],
            "title": decode(row[2]),
            "length": integer(row[4]),
            "disambiguation": decode(row[5]),
        }

    for medium in media.values():
        for track in medium["tracks"]:
            track["recording"] = recordings.get(
                track.pop("_recording_id"), {}
            )

        medium["tracks"].sort(
            key=lambda track: track["position"]
        )

        medium.pop("_id", None)

    # Phase 8: Resolve record labels.

    label_links = defaultdict(list)
    required_labels = set()

    for row in rows(root, "release_label"):
        if row[1] not in releases:
            continue

        if row[2] == r"\N":
            continue

        required_labels.add(row[2])

        label_links[row[1]].append((
            row[2],
            decode(row[3]) or "",
        ))

    labels = {}

    for row in rows(root, "label"):
        if row[0] in required_labels:
            labels[row[0]] = {
                "id": row[1],
                "name": decode(row[2]),
            }

    for release_id, release in releases.items():
        for label_id, catalogue in label_links[release_id]:
            if label_id in labels:
                release["label-info"].append({
                    "label": labels[label_id],
                    "catalog-number": catalogue,
                })

        release["media"].sort(
            key=lambda medium: medium["position"]
        )

    return list(releases.values())


def import_metadata(payloads, apply, report_path):
    totals = Counter()

    fields = [
        "album_id",
        "release_mbid",
        "title",
        "status",
        "tracks",
        "known_track_durations",
        "error",
    ]

    report_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with report_path.open(
        "a", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fields,
        )

        if file.tell() == 0:
            writer.writeheader()

        for index, payload in enumerate(payloads, 1):
            album_id = payload["_album_id"]

            record = {
                "album_id": album_id,
                "release_mbid": payload["id"],
                "title": payload["title"],
                "tracks": 0,
                "known_track_durations": 0,
                "error": "",
            }

            try:
                result = enrich_album(
                    album_id,
                    payload,
                    dry_run=not apply,
                )

                durations = sum(
                    track.get("length") is not None
                    for medium in payload["media"]
                    for track in medium["tracks"]
                )

                record.update(
                    status="success" if apply else "dry_run",
                    tracks=result["tracks"],
                    known_track_durations=durations,
                )

                totals["succeeded"] += 1
                totals["tracks"] += result["tracks"]
                totals["recordings"] += result["recordings"]
                totals["known_track_durations"] += durations
                totals["labels"] += result["labels"]

            except Exception as exc:
                record.update(
                    status="failed",
                    error=str(exc),
                )

                totals["failed"] += 1

            writer.writerow(record)
            file.flush()

            if (
                index % 100 == 0
                or record["status"] == "failed"
                or len(payloads) <= 10
            ):
                print(
                    f"[{index:,}/{len(payloads):,}] "
                    f"{record['status']} | "
                    f"{record['title']} | "
                    f"{record['error']}",
                    flush=True,
                )

    print("\nBULK IMPORT SUMMARY")
    print("=" * 65)

    for key, value in totals.items():
        print(f"{key:30s} {value:,}")

    return totals


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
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
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    schema = (
        args.root / "SCHEMA_SEQUENCE"
    ).read_text().strip()

    if schema != "31":
        raise RuntimeError(
            f"Unsupported schema version: {schema}"
        )

    targets = load_targets(args.limit)

    print("BULK ALBUM METADATA ENRICHMENT")
    print("=" * 65)
    print(f"Target albums: {len(targets):,}")
    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("External API requests: 0")

    if not targets:
        return 0

    payloads = collect_metadata(
        args.root,
        targets,
    )

    print(f"\nPrepared editions: {len(payloads):,}")
    print(
        f"Targets without selected edition: "
        f"{len(targets) - len(payloads):,}"
    )

    totals = import_metadata(
        payloads,
        args.apply,
        Path(
            "data_pipeline/data/albums/"
            "bulk_metadata_import_report.csv"
        ),
    )

    return 1 if totals["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
