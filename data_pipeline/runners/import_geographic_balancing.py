"""Import validated country-decade balancing selections."""

import argparse

from collections import Counter
from pathlib import Path
from uuid import UUID

from database.connection import get_connection

from data_pipeline.artists.import_artists import transform_artist
from data_pipeline.albums.import_albums import transform_album

from data_pipeline.runners.import_historical_expansion import (
    ROOT,
    read_jsonl,
    insert_artist,
    build_group,
    qualifying_release,
    persist,
    verify_links,
)

from data_pipeline.runners.prepare_historical_expansion import (
    special_identity,
)

from app.posthumous_releases import date_bounds


FOLDER = Path.home() / "mce_datasets/geographic_balancing"


def validate(releases, artists, snapshot):
    required = set()
    seen = set()

    for release in releases:
        mid = release["musicbrainz_id"]
        UUID(mid)
        UUID(release["official_release_mbid"])

        if mid in seen:
            raise ValueError("Duplicate release")

        seen.add(mid)

        if release["snapshot"] != snapshot:
            raise ValueError("Release snapshot mismatch")

        if release["selection_basis"] != "country_decade_balancing":
            raise ValueError("Unexpected selection basis")

        if release["review_category"] != "official_edition":
            raise ValueError("Unqualified edition")

        if not qualifying_release(release):
            raise ValueError("Unqualified release format")

        raw_date = release["official_release_date_raw"]

        if not date_bounds(raw_date):
            raise ValueError("Invalid release date")

        if not 1900 <= int(raw_date[:4]) <= 2026:
            raise ValueError("Release outside supported period")

        credits = release["artist_credits"]

        if not credits:
            raise ValueError("Missing artist credits")

        credited = {
            credit["musicbrainz_id"] for credit in credits
        }

        if not set(release["selected_artist_mbids"]) <= credited:
            raise ValueError("Missing selected artist")

        for credit in credits:
            artist_mid = credit["musicbrainz_id"]
            UUID(artist_mid)

            raw = artists[artist_mid]

            if raw["_snapshot_timestamp"] != snapshot:
                raise ValueError("Artist snapshot mismatch")

            if raw["name"] != credit["name"]:
                raise ValueError("Artist name mismatch")

            if special_identity({
                "musicbrainz_id": artist_mid,
                "name": raw["name"],
            }):
                raise ValueError("Special artist identity")

            required.add(artist_mid)

    return required


def geographic_group(release, identities):
    group = build_group(release, identities)

    group["_selection_basis"] = "country_decade_balancing"

    group["_geographical_source_evidence"] = group.pop(
        "_historical_source_evidence"
    )

    return group


def validate_fields(conn, releases, artists, required):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name, column_name,
                   character_maximum_length
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name IN (
                  'artists', 'albums', 'artist_albums',
                  'artist_catalog_metadata'
              )
              AND character_maximum_length IS NOT NULL
        """)

        limits = {
            (table, column): length
            for table, column, length in cur.fetchall()
        }

    def check(table, data):
        for column, value in data.items():
            if not isinstance(value, str):
                continue

            limit = limits.get((table, column))

            if "\x00" in value or (
                limit is not None and len(value) > limit
            ):
                raise ValueError(
                    f"Invalid field: {table}.{column}"
                )

    identities = {mid: 0 for mid in required}

    for mid in required:
        raw = artists[mid]

        check("artists", transform_artist(raw))

        check("artist_catalog_metadata", {
            "sort_name": raw["sort-name"],
        })

    for release in releases:
        group = geographic_group(release, identities)

        check("albums", transform_album(group))

        for credit in group["credits"]:
            check("artist_albums", {
                "artist_role": "primary",
                "credited_as": credit["credited_as"],
            })


def run(apply=False, folder=FOLDER):
    if (ROOT / "SCHEMA_SEQUENCE").read_text().strip() != "31":
        raise RuntimeError("Unsupported source schema")

    snapshot = (ROOT / "TIMESTAMP").read_text().strip()

    releases = read_jsonl(folder / "prepared_releases.jsonl")
    artist_rows = read_jsonl(folder / "prepared_artists.jsonl")

    artists = {
        artist["id"]: artist for artist in artist_rows
    }

    if not releases or not artists:
        raise ValueError("Empty prepared dataset")

    if len(artists) != len(artist_rows):
        raise ValueError("Duplicate artist identities")

    required = validate(releases, artists, snapshot)

    with get_connection() as conn:
        with conn.transaction():
            if not apply:
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")

            validate_fields(conn, releases, artists, required)

            with conn.cursor() as cur:
                cur.execute("""
                    SELECT musicbrainz_id, country
                    FROM artists
                """)

                current = cur.fetchall()

                cur.execute("""
                    SELECT musicbrainz_id
                    FROM albums
                    WHERE musicbrainz_id IS NOT NULL
                """)

                existing_releases = {
                    str(row[0]) for row in cur.fetchall()
                }

            existing = {
                str(mid) for mid, _ in current
                if mid is not None
            }

            new = required - existing

            new_releases = {
                release["musicbrainz_id"]
                for release in releases
            } - existing_releases

            before = Counter(
                country or "Unknown"
                for _, country in current
            )

            additions = Counter(
                artists[mid]["country"] or "Unknown"
                for mid in new
            )

            after = before + additions

            print("GEOGRAPHICAL BALANCING IMPORT")
            print("=" * 70)
            print("Mode:", "APPLY" if apply else "DRY RUN")
            print(f"Validated artists:  {len(required):,}")
            print(f"Validated releases: {len(releases):,}")
            print(f"New artists:        {len(new):,}")
            print(f"New releases:       {len(new_releases):,}")

            print("\nPROJECTED GEOGRAPHICAL METRICS")

            for label, counts in (
                ("Before", before),
                ("After", after),
            ):
                known = {
                    code: count
                    for code, count in counts.items()
                    if code != "Unknown"
                }

                total = sum(known.values())

                print(f"\n{label}")
                print(f"Artists: {sum(counts.values()):,}")
                print(f"Geographical codes: {len(known):,}")
                print(
                    f"Known geography: "
                    f"{100 * total / sum(counts.values()):.2f}%"
                )
                print(
                    f"US share: "
                    f"{100 * known.get('US', 0) / total:.2f}%"
                )
                print(
                    f"HHI: "
                    f"{sum((n / total)**2 for n in known.values()):.6f}"
                )

            print("\nPASS: Candidate and field validation")

            if not apply:
                print("DATABASE MODIFICATIONS: 0")
                print("EXTERNAL API REQUESTS: 0")
                return

            identities = {}
            added = 0

            for mid in sorted(required):
                aid, inserted = insert_artist(conn, artists[mid])
                identities[mid] = aid
                added += int(inserted)

            groups = [
                geographic_group(release, identities)
                for release in releases
            ]

            totals = persist(
                groups,
                apply=True,
                connection=conn,
            )

            if totals["failed"]:
                raise RuntimeError("Geographical import failed")

            if added != len(new):
                raise RuntimeError("Unexpected artist insert count")

            if totals["albums_added"] != len(new_releases):
                raise RuntimeError("Unexpected release insert count")

            verified = verify_links(
                conn, groups, identities
            )

    print("\nGEOGRAPHICAL IMPORT SUMMARY")
    print("=" * 70)
    print(f"Artists added: {added:,}")
    print(f"Releases added: {totals['albums_added']:,}")
    print(f"Verified associations: {verified:,}")
    print("PASS: Geographical expansion committed")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--folder", type=Path, default=FOLDER)
    args = parser.parse_args()
    run(apply=args.apply, folder=args.folder)
