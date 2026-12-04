"""Import prepared historical MusicBrainz releases."""

import argparse
import json

from collections import Counter, defaultdict, deque
from pathlib import Path

from psycopg.types.json import Jsonb

from database.connection import get_connection
from data_pipeline.artists.import_artists import transform_artist

from data_pipeline.runners.import_bulk_discographies import (
    ROOT,
    persist,
)

from data_pipeline.runners.import_bulk_geographic_expansion import (
    verify_links,
)

from app.posthumous_releases import date_bounds


FOLDER = Path.home() / "mce_datasets/historical_expansion"


def read_jsonl(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def period(release):
    year = int(release["official_release_date_raw"][:4])

    return 1950 if year >= 1950 else year // 10 * 10


def country_bucket(release, artists):
    for credit in release["artist_credits"]:
        country = artists[credit["musicbrainz_id"]]["country"]

        if country:
            return country

    return "Unknown"


def qualifying_release(release):
    return (
        release["primary_type"] in {"Album", "Single", "EP"}
        and not set(release["secondary_types"]) & {
            "Audiobook", "Audio drama", "Spokenword"
        }
    )


def select_full(releases):
    return [
        release for release in releases
        if qualifying_release(release)
    ]


def select_pilot(releases, artists, per_period=10):
    buckets = defaultdict(lambda: defaultdict(deque))

    for release in releases:
        if not qualifying_release(release):
            continue

        buckets[period(release)][
            country_bucket(release, artists)
        ].append(release)

    selected = []

    for year, countries in sorted(buckets.items()):
        count = 0

        while count < per_period and any(countries.values()):
            for country in sorted(countries):
                if countries[country]:
                    selected.append(countries[country].popleft())
                    count += 1

                if count >= per_period:
                    break

    return selected


def insert_artist(conn, raw):
    data = transform_artist(raw)

    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO artists (
                musicbrainz_id,
                name,
                artist_type,
                country,
                begin_date,
                end_date
            )
            VALUES (
                %(musicbrainz_id)s,
                %(name)s,
                %(artist_type)s,
                %(country)s,
                %(begin_date)s,
                %(end_date)s
            )
            ON CONFLICT (musicbrainz_id)
            DO NOTHING
            RETURNING artist_id
        """, data)

        result = cur.fetchone()

        if result is None:
            cur.execute("""
                SELECT artist_id
                FROM artists
                WHERE musicbrainz_id = %s
            """, (raw["id"],))

            return cur.fetchone()[0], False

        artist_id = result[0]

        cur.execute("""
            INSERT INTO artist_source_records (
                artist_id,
                source_name,
                external_id,
                raw_data
            )
            VALUES (%s, 'MusicBrainz', %s, %s)
        """, (
            artist_id,
            raw["id"],
            Jsonb(raw),
        ))

        cur.execute("""
            INSERT INTO artist_catalog_metadata (
                artist_id,
                sort_name,
                source_snapshot
            )
            VALUES (%s, %s, %s)
            ON CONFLICT (artist_id)
            DO NOTHING
        """, (
            artist_id,
            raw["sort-name"],
            raw["_snapshot_timestamp"],
        ))

        return artist_id, True


def build_group(release, identities):
    return {
        "id": release["musicbrainz_id"],
        "title": release["title"],
        "primary-type": release["primary_type"],
        "secondary-types": release["secondary_types"],
        "first-release-date": release["official_release_date_raw"],
        "_date_basis": "earliest_documented_official_edition",
        "_historical_source_evidence": release,
        "credits": [
            {
                "artist_id": identities[credit["musicbrainz_id"]],
                "artist_mbid": credit["musicbrainz_id"],
                "artist_name": credit["name"],
                "credited_as": credit["credited_as"],
            }
            for credit in release["artist_credits"]
        ],
    }


def run(apply=False, full=False):
    if (ROOT / "SCHEMA_SEQUENCE").read_text().strip() != "31":
        raise RuntimeError("Unsupported source schema")

    snapshot = (ROOT / "TIMESTAMP").read_text().strip()

    releases = read_jsonl(FOLDER / "prepared_releases.jsonl")
    artist_rows = read_jsonl(FOLDER / "prepared_artists.jsonl")

    artists = {artist["id"]: artist for artist in artist_rows}

    if len(artists) != len(artist_rows):
        raise RuntimeError("Duplicate artist identities")

    selected = (
        select_full(releases)
        if full
        else select_pilot(releases, artists)
    )

    if not selected:
        raise RuntimeError("No qualifying releases")

    if not full and len(selected) != 60:
        raise RuntimeError("Incomplete historical pilot")

    if len({r["musicbrainz_id"] for r in selected}) != len(selected):
        raise RuntimeError("Duplicate release identities")

    required = set()

    for release in selected:
        if release["snapshot"] != snapshot:
            raise RuntimeError("Release snapshot mismatch")

        if release["review_category"] != "official_edition":
            raise RuntimeError("Unqualified edition")

        if not date_bounds(release["official_release_date_raw"]):
            raise RuntimeError("Invalid release date")

        if not 1900 <= int(release["official_release_date_raw"][:4]) <= 1954:
            raise RuntimeError("Release outside historical scope")

        if not release["artist_credits"]:
            raise RuntimeError("Missing artist credits")

        for credit in release["artist_credits"]:
            mid = credit["musicbrainz_id"]
            raw = artists[mid]

            if raw["_snapshot_timestamp"] != snapshot:
                raise RuntimeError("Artist snapshot mismatch")

            if raw["name"] != credit["name"]:
                raise RuntimeError("Artist name mismatch")

            required.add(mid)

    print(
        "FULL HISTORICAL EXPANSION"
        if full else "HISTORICAL EXPANSION PILOT"
    )
    print("=" * 70)
    print("Mode:", "APPLY" if apply else "DRY RUN")
    print(f"Selected releases: {len(selected):,}")
    print(f"Required artist identities: {len(required):,}")

    print("\nPILOT PERIODS")

    for year, count in sorted(
        Counter(period(r) for r in selected).items()
    ):
        print(f"{year:<15} {count:>8,}")

    print("\nARTIST COUNTRY COVERAGE")

    geography = Counter(
        artists[mid]["country"] or "Unknown"
        for mid in required
    )

    for country, count in geography.most_common():
        print(f"{country:<15} {count:>8,}")

    print("\nRELEASE PREVIEW")

    for release in selected[:60]:
        print(
            f"{release['official_release_date_raw']} | "
            f"{country_bucket(release, artists)} | "
            f"{release['primary_type']} | "
            f"{release['title']}"
        )

    # Check current database state without writing anything.
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                SELECT COUNT(*)
                FROM artists
                WHERE musicbrainz_id = ANY(%s::uuid[])
            """, (sorted(required),))

            existing_artists = cur.fetchone()[0]

            cur.execute("""
                SELECT COUNT(*)
                FROM albums
                WHERE musicbrainz_id = ANY(%s::uuid[])
            """, ([r["musicbrainz_id"] for r in selected],))

            existing_releases = cur.fetchone()[0]

        conn.rollback()

    print("\nEXPECTED DATABASE CHANGES")
    print(f"New artists: {len(required) - existing_artists:,}")
    print(f"New releases: {len(selected) - existing_releases:,}")

    if not apply:
        print("\nDATABASE MODIFICATIONS: 0")
        print("EXTERNAL API REQUESTS: 0")
        return

    identities = {}
    added = 0

    with get_connection() as conn:
        with conn.transaction():
            for mid in sorted(required):
                artist_id, inserted = insert_artist(
                    conn, artists[mid]
                )

                identities[mid] = artist_id
                added += int(inserted)

            groups = [
                build_group(release, identities)
                for release in selected
            ]

            totals = persist(
                groups,
                apply=True,
                connection=conn,
            )

            if totals["failed"]:
                raise RuntimeError("Historical import failed")

            verified = verify_links(
                conn, groups, identities
            )

    print("\nHISTORICAL IMPORT SUMMARY")
    print(f"Artists added: {added:,}")
    print(f"Releases added: {totals['albums_added']:,}")
    print(
        f"Artist-release links added: "
        f"{totals['artist_album_links_added']:,}"
    )
    print(f"Verified associations: {verified:,}")
    print("PASS: Historical import committed")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    run(apply=args.apply, full=args.full)
