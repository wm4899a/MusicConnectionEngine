"""Import musical personnel credits from MusicBrainz schema 31."""

import argparse
import csv
from collections import Counter
from pathlib import Path
from database.connection import get_connection
from data_pipeline.album_metadata.import_bulk_metadata import (
    decode,
    date_value,
)
from data_pipeline.album_metadata.extraction import (
    extract_personnel_relationships,
    extract_credit_instruments,
)
from data_pipeline.album_metadata.repository import (
    upsert_music_credit,
    upsert_credit_artist,
    link_credit_instrument,
)
from data_pipeline.album_metadata.personnel_eligibility import (
    personnel_eligibility,
)
from data_pipeline.musicbrainz.relationship_attributes import (
    load_relationship_attributes,
    to_credit_attributes,
)


ROOT = Path.home() / "MusicBrainzBulk"

REPORT = Path(
    "data_pipeline/data/albums/bulk_credits_report.csv"
)


def rows(table):
    print(f"\nScanning {table}...", flush=True)

    count = 0

    with (ROOT / "mbdump" / table).open(
        encoding="utf-8"
    ) as file:
        for count, line in enumerate(file, 1):
            yield line.rstrip("\n").split("\t")

            if count % 5_000_000 == 0:
                print(f"  {count:,} rows scanned", flush=True)

    print(f"  Finished: {count:,} rows", flush=True)


def load_targets(limit=None):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT recording_id, musicbrainz_id
                FROM recordings
                ORDER BY recording_id
                LIMIT %s
            """, (limit,))

            recordings = {
                str(mbid): db_id
                for db_id, mbid in cur.fetchall()
            }

            cur.execute("""
                SELECT release_id, musicbrainz_id
                FROM album_releases
                ORDER BY release_id
                LIMIT %s
            """, (limit,))

            releases = {
                str(mbid): db_id
                for db_id, mbid in cur.fetchall()
            }

    return recordings, releases


def collect_relationships(limit=None):
    recordings, releases = load_targets(limit)

    print(f"Target recordings: {len(recordings):,}")
    print(f"Target releases: {len(releases):,}")

    targets = {
        "recording": {},
        "release": {},
    }

    for row in rows("recording"):
        if row[1] in recordings:
            targets["recording"][row[0]] = (
                row[1], recordings[row[1]]
            )

    for row in rows("release"):
        if row[1] in releases:
            targets["release"][row[0]] = (
                row[1], releases[row[1]]
            )

    relationships = []
    artist_ids = set()
    link_ids = set()

    for scope in ("recording", "release"):
        for row in rows(f"l_artist_{scope}"):
            target = targets[scope].get(row[3])

            if target is None:
                continue

            relationships.append((
                scope,
                target,
                row[1],
                row[2],
                decode(row[7]),
            ))

            link_ids.add(row[1])
            artist_ids.add(row[2])

    print(f"Relevant relationships: {len(relationships):,}")
    print(f"Related artist identities: {len(artist_ids):,}")

    links = {}

    for row in rows("link"):
        if row[0] in link_ids:
            links[row[0]] = {
                "type_id": row[1],
                "begin": date_value(*row[2:5]),
                "end": date_value(*row[5:8]),
            }

    link_types = {
        row[0]: {
            "id": row[3],
            "name": decode(row[6]),
            "entity0": row[4],
            "entity1": row[5],
        }
        for row in rows("link_type")
    }

    attributes = load_relationship_attributes(
        rows, link_ids, decode
    )

    artist_types = {
        row[0]: decode(row[1])
        for row in rows("artist_type")
    }

    countries = {
        row[0]: decode(row[1])
        for row in rows("iso_3166_1")
    }

    artists = {}

    for row in rows("artist"):
        if row[0] in artist_ids:
            artists[row[0]] = {
                "id": row[1],
                "name": decode(row[2]),
                "type": artist_types.get(row[10]),
                "country": countries.get(row[11]),
            }

    for scope, target, lid, aid, credited_as in relationships:
        link = links.get(lid)
        artist = artists.get(aid)

        if not link or not artist:
            continue

        kind = link_types.get(link["type_id"])

        if not kind:
            continue

        if (
            kind["entity0"] != "artist"
            or kind["entity1"] != scope
        ):
            continue

        attrs = attributes.get(lid, [])

        relation = {
            "artist": artist,
            "type": kind["name"],
            "type-id": kind["id"],
            "begin": link["begin"],
            "end": link["end"],
            "target-credit": credited_as,
            **to_credit_attributes(attrs),
        }

        mbid, db_id = target

        for credit in extract_personnel_relationships(
            [relation],
            scope,
            mbid,
        ):
            yield db_id, credit


def import_credits(limit=None, apply=False, allow_new_artists=False):
    totals = Counter()
    roles = Counter()

    REPORT.parent.mkdir(parents=True, exist_ok=True)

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
            }

            cur.execute("""
                SELECT musicbrainz_id, instrument_id
                FROM instruments
            """)

            instruments = {
                str(mbid): instrument_id
                for mbid, instrument_id in cur.fetchall()
            }

        conn.commit()

        with REPORT.open(
            "a", encoding="utf-8", newline=""
        ) as file:
            writer = csv.writer(file)

            if file.tell() == 0:
                writer.writerow([
                    "scope",
                    "entity_mbid",
                    "artist_mbid",
                    "role",
                    "status",
                    "error",
                ])

            for index, (db_id, credit) in enumerate(
                collect_relationships(limit), 1
            ):
                mbid = credit["artist_musicbrainz_id"]
                artist_id = artists.get(mbid)
                new_artist_id = None

                if not artist_id and not allow_new_artists:
                    totals["deferred_new_artist"] += 1
                    continue

                if not artist_id:
                    eligible, reason = personnel_eligibility(credit)

                    if not eligible:
                        totals[f"deferred_{reason}"] += 1

                        writer.writerow([
                            credit["scope"],
                            credit["entity_musicbrainz_id"],
                            mbid,
                            credit["role"],
                            "deferred",
                            reason,
                        ])

                        file.flush()
                        continue

                try:
                    with conn.transaction():
                        with conn.cursor() as cur:
                            if not artist_id:
                                artist_id = upsert_credit_artist(
                                    cur, credit
                                )
                                new_artist_id = artist_id

                            kwargs = (
                                {"recording_id": db_id}
                                if credit["scope"] == "recording"
                                else {"release_id": db_id}
                            )

                            credit_id = upsert_music_credit(
                                cur,
                                artist_id,
                                credit,
                                **kwargs,
                            )

                            associations = extract_credit_instruments(
                                [credit],
                                instruments.keys(),
                            )

                            for item in associations:
                                link_credit_instrument(
                                    cur,
                                    credit_id,
                                    instruments[
                                        item["instrument_musicbrainz_id"]
                                    ],
                                )

                            if not apply:
                                from psycopg import Rollback
                                raise Rollback()

                    if apply and new_artist_id is not None:
                        artists[mbid] = new_artist_id

                    totals["processed"] += 1
                    totals["instrument_associations"] += len(
                        associations
                    )
                    roles[credit["role"]] += 1

                except Exception as exc:
                    totals["failed"] += 1

                    writer.writerow([
                        credit["scope"],
                        credit["entity_musicbrainz_id"],
                        mbid,
                        credit["role"],
                        "failed",
                        str(exc),
                    ])

                    file.flush()

                if index % 1000 == 0:
                    print(
                        f"Relationships examined: {index:,} | "
                        f"{dict(totals)}",
                        flush=True,
                    )

    print("\nBULK CREDIT SUMMARY")
    print("=" * 65)

    for key, value in totals.items():
        print(f"{key:30s} {value:,}")

    print("\nCREDIT ROLES")

    for role, count in roles.most_common(30):
        print(f"{role:30s} {count:,}")

    return totals


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument("--limit", type=int)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--allow-new-artists",
        action="store_true",
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    if (ROOT / "SCHEMA_SEQUENCE").read_text().strip() != "31":
        raise RuntimeError("Unsupported dump schema.")

    print("BULK MUSICAL CREDIT ENRICHMENT")
    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("External API requests: 0")

    totals = import_credits(
        limit=args.limit,
        apply=args.apply,
        allow_new_artists=args.allow_new_artists,
    )

    return 1 if totals["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())