"""Recover artist countries from documented area containment."""

import argparse

from collections import Counter, defaultdict, deque

from psycopg.types.json import Jsonb
from database.connection import get_connection


def resolve(start, areas, parents):
    queue = deque([(start, [start])])
    visited = set()
    matches = {}
    unknown_boundary = False

    while queue:
        current, path = queue.popleft()

        if current in visited:
            continue

        visited.add(current)
        area = areas[current]

        if area["type"] == "Country":
            if area["code"]:
                matches.setdefault(area["code"], path)
            else:
                unknown_boundary = True

            continue

        for parent in sorted(parents.get(current, ())):
            queue.append((parent, path + [parent]))

    return matches, unknown_boundary


def collect(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT area_id, name, area_type,
                   country_code, ended, musicbrainz_id
            FROM musicbrainz_areas
        """)

        areas = {
            aid: {
                "name": name,
                "type": kind,
                "code": code,
                "ended": ended,
                "musicbrainz_id": str(mid),
            }
            for aid, name, kind, code, ended, mid
            in cur.fetchall()
        }

        cur.execute("""
            SELECT child_area_id, parent_area_id,
                   begin_date_raw, end_date_raw,
                   ended, source_relationship_id,
                   source_snapshot
            FROM musicbrainz_area_parents
        """)

        parents = defaultdict(set)
        safe_parents = defaultdict(set)
        evidence = {}

        for child, parent, begin, end, ended, rid, snapshot in cur.fetchall():
            parents[child].add(parent)

            if (
                ended is False
                and not begin
                and not end
                and areas[child]["ended"] is False
                and areas[parent]["ended"] is False
            ):
                safe_parents[child].add(parent)

                evidence[(child, parent)] = {
                    "relationship_id": rid,
                    "snapshot": snapshot,
                }

        cur.execute("""
            SELECT a.artist_id, a.musicbrainz_id,
                   a.name, aa.area_id,
                   aa.source_snapshot
            FROM artists a
            LEFT JOIN artist_area_associations aa
              ON aa.artist_id = a.artist_id
             AND aa.association_type = 'associated_area'
            WHERE (
                a.country IS NULL
                OR TRIM(a.country) = ''
            )
              AND a.musicbrainz_id IS NOT NULL
            ORDER BY a.artist_id
        """)

        targets = cur.fetchall()

    proposals = []
    counts = Counter()

    for aid, mid, name, area_id, snapshot in targets:
        if area_id is None:
            counts["no_associated_area"] += 1
            continue

        matches, boundary = resolve(
            area_id, areas, parents
        )

        safe, safe_boundary = resolve(
            area_id, areas, safe_parents
        )

        if len(matches) > 1:
            counts["conflicting_countries"] += 1
            continue

        if boundary or safe_boundary:
            counts["unresolved_country_boundary"] += 1
            continue

        if not matches:
            counts["no_country_path"] += 1
            continue

        if (
            set(matches) != set(safe)
            or areas[area_id]["ended"] is not False
        ):
            counts["historical_or_dated_path_only"] += 1
            continue

        country, path = next(iter(safe.items()))

        if len(country) != 2 or not country.isalpha():
            counts["invalid_country_code"] += 1
            continue

        method = (
            "direct_country"
            if len(path) == 1
            else "unambiguous_containment"
        )

        proposals.append({
            "artist_id": aid,
            "musicbrainz_id": str(mid),
            "name": name,
            "country": country,
            "method": method,
            "association_type": "associated_area",
            "association_snapshot": snapshot,
            "area_path": [
                {"area_id": node, **areas[node]}
                for node in path
            ],
            "relationships": [
                evidence[(child, parent)]
                for child, parent in zip(path, path[1:])
            ],
        })

        counts[method] += 1

    return proposals, counts


def run(apply=False):
    with get_connection() as conn:
        with conn.transaction():
            if not apply:
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")

            proposals, counts = collect(conn)

            print("ARTIST COUNTRY RESOLUTION")
            print("=" * 65)
            print("Mode:", "APPLY" if apply else "DRY RUN")

            for status, count in counts.most_common():
                print(f"{status:<40} {count:>8,}")

            print(f"\nProposed resolutions: {len(proposals):,}")

            print("\nCOUNTRY DISTRIBUTION")

            for code, count in Counter(
                p["country"] for p in proposals
            ).most_common():
                print(f"{code:<15} {count:>8,}")

            if not apply:
                print("\nDATABASE MODIFICATIONS: 0")
                return

            updated = 0

            with conn.cursor() as cur:
                for proposal in proposals:
                    cur.execute("""
                        UPDATE artists
                        SET country = %s,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE artist_id = %s
                          AND (
                              country IS NULL
                              OR TRIM(country) = ''
                          )
                        RETURNING artist_id
                    """, (
                        proposal["country"],
                        proposal["artist_id"],
                    ))

                    if cur.fetchone() is None:
                        continue

                    cur.execute("""
                        INSERT INTO artist_source_records (
                            artist_id,
                            source_name,
                            external_id,
                            raw_data
                        )
                        VALUES (%s, %s, %s, %s)
                    """, (
                        proposal["artist_id"],
                        "MusicBrainzArea",
                        proposal["musicbrainz_id"],
                        Jsonb(proposal),
                    ))

                    updated += 1

            print(f"\nCountries updated: {updated:,}")
            print(f"Source records preserved: {updated:,}")

    print("PASS: Country resolution committed")
    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    run(apply=args.apply)
