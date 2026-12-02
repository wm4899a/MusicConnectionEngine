"""Import targeted geographic artist and album expansion."""

import argparse
import csv
import re

from collections import Counter
from uuid import UUID

from database.connection import get_connection

from data_pipeline.runners.import_bulk_discographies import (
    ROOT,
    collect,
    persist,
)


INPUT = ROOT / "geographic_expansion_round2.csv"


def load_candidates(path):
    candidates = {}

    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            mbid = str(UUID(row["musicbrainz_id"]))
            name = row["name"].strip()
            country = row["country"].strip().upper()

            if mbid in candidates:
                raise ValueError("Duplicate artist identity")

            if not name or len(name) > 255:
                raise ValueError("Invalid artist name")

            if not re.fullmatch(r"[A-Z]{2}", country):
                raise ValueError("Invalid country code")

            candidates[mbid] = {
                "name": name,
                "country": country,
            }

    if not candidates:
        raise ValueError("Empty candidate source")

    return candidates


def qualifying_artists(candidates, groups):
    qualified = set()

    for group in groups:
        for credit in group["credits"]:
            mbid = credit["artist_mbid"]

            if mbid not in candidates:
                raise ValueError("Unexpected artist credit")

            if (
                credit["artist_name"].strip()
                != candidates[mbid]["name"]
            ):
                raise ValueError("Source artist name mismatch")

            qualified.add(mbid)

    return {
        mbid: candidates[mbid]
        for mbid in sorted(qualified)
    }


def insert_artists(conn, candidates):
    identities = {}
    added = 0

    with conn.cursor() as cur:
        for mbid, artist in candidates.items():
            cur.execute("""
                INSERT INTO artists (
                    musicbrainz_id,
                    name,
                    country
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (musicbrainz_id)
                DO NOTHING
                RETURNING artist_id
            """, (
                mbid,
                artist["name"],
                artist["country"],
            ))

            result = cur.fetchone()

            if result:
                identities[mbid] = result[0]
                added += 1
                continue

            cur.execute("""
                SELECT artist_id, country
                FROM artists
                WHERE musicbrainz_id = %s
            """, (mbid,))

            artist_id, country = cur.fetchone()

            if country != artist["country"]:
                raise RuntimeError(
                    f"Existing country conflict: {mbid}"
                )

            identities[mbid] = artist_id

    return identities, added


def attach_artist_ids(groups, identities):
    for group in groups:
        for credit in group["credits"]:
            credit["artist_id"] = identities[
                credit["artist_mbid"]
            ]


def verify_links(conn, groups, identities):
    expected = {
        (
            credit["artist_id"],
            group["id"],
        )
        for group in groups
        for credit in group["credits"]
    }

    with conn.cursor() as cur:
        cur.execute("""
            SELECT aa.artist_id, a.musicbrainz_id
            FROM artist_albums aa
            JOIN albums a
                ON a.album_id = aa.album_id
            WHERE aa.artist_id = ANY(%s::bigint[])
        """, (list(identities.values()),))

        actual = {
            (artist_id, str(mbid))
            for artist_id, mbid in cur.fetchall()
        }

    missing = expected - actual

    if missing:
        raise RuntimeError(
            f"Missing artist-album links: {len(missing)}"
        )

    return len(expected)


def run(apply=False):
    if (ROOT / "SCHEMA_SEQUENCE").read_text().strip() != "31":
        raise RuntimeError("Unsupported source schema")

    candidates = load_candidates(INPUT)

    print("BULK GEOGRAPHIC EXPANSION")
    print("=" * 70)
    print("Mode:", "APPLY" if apply else "DRY RUN")
    print(f"Candidate artists: {len(candidates):,}")

    groups = collect(
        candidate_path=INPUT,
        artist_ids={
            mbid: None
            for mbid in candidates
        },
    )

    qualified = qualifying_artists(
        candidates,
        groups,
    )

    if not qualified or not groups:
        raise RuntimeError("No qualifying expansion records")

    print("\nEXPANSION PLAN")
    print(f"Qualifying artists: {len(qualified):,}")
    print(
        f"Deferred artists: "
        f"{len(candidates) - len(qualified):,}"
    )
    print(f"Qualifying albums: {len(groups):,}")

    countries = Counter(
        row["country"]
        for row in qualified.values()
    )

    print(f"Countries represented: {len(countries):,}")

    for country, count in sorted(countries.items()):
        print(f"  {country}: {count:,}")

    if not apply:
        totals = persist(groups, apply=False)

        if totals["failed"]:
            raise RuntimeError("Album validation failed")

        print("\nDATABASE MODIFICATIONS: 0")
        return

    with get_connection() as conn:
        with conn.transaction():
            identities, artists_added = insert_artists(
                conn,
                qualified,
            )

            attach_artist_ids(
                groups,
                identities,
            )

            totals = persist(
                groups,
                apply=True,
                connection=conn,
            )

            if totals["failed"]:
                raise RuntimeError("Album ingestion failed")

            verified = verify_links(
                conn,
                groups,
                identities,
            )

            print("\nPASS: All artist-album links verified")

    print("\nFINAL EXPANSION SUMMARY")
    print("=" * 70)
    print(f"Artists added: {artists_added:,}")
    print(f"Albums added: {totals['albums_added']:,}")
    print(
        f"Artist-album links added: "
        f"{totals['artist_album_links_added']:,}"
    )
    print(f"Verified associations: {verified:,}")
    print("PASS: Geographic expansion committed")
    print("EXTERNAL API REQUESTS: 0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()
    run(apply=args.apply)


if __name__ == "__main__":
    main()