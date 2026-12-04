"""Expand candidate artist discographies from MusicBrainz schema 31."""

import argparse

from pathlib import Path
from collections import defaultdict, Counter
from psycopg.types.json import Jsonb

from database.connection import get_connection

from data_pipeline.albums.import_albums import transform_album

from data_pipeline.album_metadata.import_bulk_metadata import (
    decode,
    date_value,
)
from contextlib import nullcontext


ROOT = Path.home() / "MusicBrainzBulk"

CANDIDATES = Path(
    "data_pipeline/data/balanced_expansion/artist_candidates.csv"
)


def rows(table):
    print(f"Scanning {table}...", flush=True)

    with (ROOT / "mbdump" / table).open(
        encoding="utf-8"
    ) as file:
        for index, line in enumerate(file, 1):
            yield line.rstrip("\n").split("\t")

            if index % 5_000_000 == 0:
                print(f"  {index:,} rows scanned", flush=True)


def collect(candidate_path=CANDIDATES, artist_ids=None):
    import csv

    with candidate_path.open(encoding="utf-8") as file:
        candidates = {
            row["musicbrainz_id"]
            for row in csv.DictReader(file)
        }

    if artist_ids is None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT musicbrainz_id, artist_id
                    FROM artists
                    WHERE musicbrainz_id IS NOT NULL
                """)

                artists = {
                    str(mbid): artist_id
                    for mbid, artist_id in cur.fetchall()
                    if str(mbid) in candidates
                }

    else:
        artists = {
            mbid: artist_id
            for mbid, artist_id in artist_ids.items()
            if mbid in candidates
        }

    source_artists = {}

    for row in rows("artist"):
        if row[1] in artists:
            source_artists[row[0]] = (
                artists[row[1]], row[1], decode(row[2])
            )

    credits = defaultdict(list)

    for row in rows("artist_credit_name"):
        artist = source_artists.get(row[2])

        if artist:
            credits[row[0]].append({
                "artist_id": artist[0],
                "artist_mbid": artist[1],
                "artist_name": artist[2],
                "credited_as": decode(row[3]),
            })

    primary_types = {
        row[0]: decode(row[1])
        for row in rows("release_group_primary_type")
    }

    groups = {}

    for row in rows("release_group"):
        if row[3] not in credits:
            continue

        if primary_types.get(row[4]) != "Album":
            continue

        groups[row[0]] = {
            "id": row[1],
            "title": decode(row[2]),
            "primary-type": "Album",
            "secondary-types": [],
            "first-release-date": None,
            "credits": credits[row[3]],
        }

    excluded = set()

    for row in rows("release_group_secondary_type_join"):
        if row[0] in groups:
            excluded.add(row[0])

    for group_id in excluded:
        groups.pop(group_id, None)

    print(f"Qualifying albums: {len(groups):,}")

    release_groups = {}

    for row in rows("release"):
        if row[4] in groups:
            release_groups[row[0]] = row[4]

    def update_date(release_id, date):
        group_id = release_groups.get(release_id)

        if group_id is None or not date:
            return

        group = groups[group_id]
        old = group["first-release-date"]

        if old is None or date < old:
            group["first-release-date"] = date

    for row in rows("release_country"):
        if row[0] in release_groups:
            update_date(
                row[0], date_value(*row[2:5])
            )

    for row in rows("release_unknown_country"):
        if row[0] in release_groups:
            update_date(
                row[0], date_value(*row[1:4])
            )

    return list(groups.values())

def persist(groups, apply=False, connection=None):
    totals = Counter()

    snapshot = (
        ROOT / "TIMESTAMP"
    ).read_text().strip()

    context = (
        get_connection()
        if connection is None
        else nullcontext(connection)
    )

    with context as conn:
        for index, group in enumerate(groups, 1):
            try:
                data = transform_album(group)

                if not apply:
                    totals["eligible_albums"] += 1

                    if index <= 10:
                        print(
                            f"PREVIEW | {group['title']}"
                            f" | {group['first-release-date']}"
                        )

                    continue

                with conn.transaction():
                    with conn.cursor() as cur:
                        cur.execute("""
                            INSERT INTO albums (
                                musicbrainz_id,
                                title,
                                primary_type,
                                secondary_types,
                                release_date,
                                release_date_raw,
                                release_date_precision
                            )
                            VALUES (
                                %(musicbrainz_id)s,
                                %(title)s,
                                %(primary_type)s,
                                %(secondary_types)s,
                                %(release_date)s,
                                %(release_date_raw)s,
                                %(release_date_precision)s
                            )
                            ON CONFLICT (musicbrainz_id)
                            DO NOTHING
                            RETURNING album_id
                        """, data)

                        result = cur.fetchone()
                        inserted = result is not None

                        if inserted:
                            album_id = result[0]
                        else:
                            cur.execute("""
                                SELECT album_id
                                FROM albums
                                WHERE musicbrainz_id = %s
                            """, (group["id"],))

                            album_id = cur.fetchone()[0]

                        links_added = 0

                        for credit in group["credits"]:
                            cur.execute("""
                                INSERT INTO artist_albums (
                                    artist_id,
                                    album_id,
                                    artist_role,
                                    credited_as
                                )
                                VALUES (%s, %s, 'primary', %s)
                                ON CONFLICT (artist_id, album_id)
                                DO NOTHING
                            """, (
                                credit["artist_id"],
                                album_id,
                                credit["credited_as"],
                            ))

                            links_added += cur.rowcount

                        if inserted or links_added:
                            payload = {
                                **group,
                                "_snapshot_timestamp": snapshot,
                                "_source": "MusicBrainz bulk export",
                            }

                            cur.execute("""
                                INSERT INTO album_source_records (
                                    album_id,
                                    source_name,
                                    external_id,
                                    raw_data
                                )
                                VALUES (%s, %s, %s, %s)
                            """, (
                                album_id,
                                "MusicBrainz",
                                group["id"],
                                Jsonb(payload),
                            ))

                totals[
                    "albums_added" if inserted
                    else "albums_already_present"
                ] += 1

                totals["artist_album_links_added"] += links_added

            except Exception as exc:
                totals["failed"] += 1

                if connection is not None:
                    raise

                print(
                    f"FAILED | {group['id']} | "
                    f"{group['title']} | {exc}",
                    flush=True,
                )

            if index % 100 == 0:
                print(
                    f"[{index:,}/{len(groups):,}] "
                    f"{dict(totals)}",
                    flush=True,
                )

    print("\nDISCOGRAPHY EXPANSION SUMMARY")
    print("=" * 65)

    for key, value in totals.items():
        print(f"{key:30s} {value:,}")

    return totals


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int)

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    if (ROOT / "SCHEMA_SEQUENCE").read_text().strip() != "31":
        raise RuntimeError("Unsupported dump schema.")

    print("BULK DISCOGRAPHY EXPANSION")
    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("External API requests: 0")
    print("Album limit per artist: NONE")

    groups = collect()

    if args.limit is not None:
        groups = groups[:args.limit]

    totals = persist(groups, args.apply)

    return 1 if totals["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
