"""Import documented artist and musical work relationships."""

import argparse
from collections import Counter
from pathlib import Path

from psycopg.types.json import Jsonb

from database.connection import get_connection
from data_pipeline.album_metadata.import_bulk_metadata import (
    decode,
    date_value,
)
from data_pipeline.musicbrainz.relationship_attributes import (
    load_relationship_attributes,
)

ROOT = Path.home() / "MusicBrainzBulk"

ARTIST_TYPES = {
    "collaboration",
    "member of band",
    "supporting musician",
    "instrumental supporting musician",
    "vocal supporting musician",
    "teacher",
    "conductor position",
    "subgroup",
    "founder",
    "artistic director",
    "composer-in-residence",
    "artist-in-residence",
}

WORK_TYPES = {
    "composer",
    "writer",
    "lyricist",
    "librettist",
    "arranger",
    "instrument arranger",
    "vocal arranger",
    "orchestrator",
    "translator",
    "adapter",
}


def rows(table):
    print(f"Scanning {table}...", flush=True)

    with (ROOT / "mbdump" / table).open(
        encoding="utf-8"
    ) as file:
        for index, line in enumerate(file, 1):
            yield line.rstrip("\n").split("\t")

            if index % 5_000_000 == 0:
                print(f"  {index:,} rows scanned", flush=True)


def collect(limit=None):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT musicbrainz_id, artist_id
                FROM artists
                WHERE musicbrainz_id IS NOT NULL
            """)
            artists = {
                str(mbid): pk for mbid, pk in cur.fetchall()
            }

            cur.execute("""
                SELECT musicbrainz_id, recording_id
                FROM recordings
            """)
            recordings = {
                str(mbid): pk for mbid, pk in cur.fetchall()
            }

    artist_map = {
        row[0]: artists[row[1]]
        for row in rows("artist")
        if row[1] in artists
    }

    recording_map = {
        row[0]: recordings[row[1]]
        for row in rows("recording")
        if row[1] in recordings
    }

    relations = {
        "artist_artist": [],
        "recording_work": [],
        "artist_work": [],
    }

    work_ids = set()

    for row in rows("l_artist_artist"):
        if row[2] in artist_map and row[3] in artist_map:
            relations["artist_artist"].append(row)

    for row in rows("l_recording_work"):
        if row[2] in recording_map:
            relations["recording_work"].append(row)
            work_ids.add(row[3])

    for row in rows("l_artist_work"):
        if row[3] in work_ids and row[2] in artist_map:
            relations["artist_work"].append(row)

    if limit:
        relations = {
            scope: values[:limit]
            for scope, values in relations.items()
        }

    link_ids = {
        row[1]
        for values in relations.values()
        for row in values
    }

    work_ids = {
        row[3]
        for scope in ("recording_work", "artist_work")
        for row in relations[scope]
    }

    types = {
        row[0]: (row[3], decode(row[6]))
        for row in rows("link_type")
    }

    links = {
        row[0]: {
            "type_id": row[1],
            "begin": date_value(*row[2:5]),
            "end": date_value(*row[5:8]),
            "ended": row[10] == "t",
        }
        for row in rows("link")
        if row[0] in link_ids
    }

    works = {
        row[0]: (row[1], decode(row[2]))
        for row in rows("work")
        if row[0] in work_ids
    }

    attributes = load_relationship_attributes(
        rows, link_ids, decode
    )

    return (
        artist_map,
        recording_map,
        relations,
        types,
        links,
        works,
        attributes,
    )


def run(limit=None, apply=False):
    (
        artists,
        recordings,
        relations,
        types,
        links,
        works,
        attributes,
    ) = collect(limit)

    totals = Counter()
    roles = Counter()

    snapshot = (ROOT / "TIMESTAMP").read_text().strip()

    work_cache = {}

    with get_connection() as conn:
        for scope, values in relations.items():
            print(
                f"\nProcessing {scope}: {len(values):,}",
                flush=True,
            )

            for index, row in enumerate(values, 1):
                link = links.get(row[1])

                if not link or link["type_id"] not in types:
                    totals["missing_link"] += 1
                    continue

                type_uuid, role = types[link["type_id"]]

                if scope == "artist_artist" and role not in ARTIST_TYPES:
                    totals["excluded"] += 1
                    continue

                if scope == "artist_work" and role not in WORK_TYPES:
                    totals["excluded"] += 1
                    continue

                if scope == "recording_work" and role != "performance":
                    totals["excluded"] += 1
                    continue

                source = (
                    recordings[row[2]]
                    if scope == "recording_work"
                    else artists[row[2]]
                )

                if scope != "artist_artist" and row[3] not in works:
                    totals["missing_work"] += 1
                    continue

                metadata = Jsonb({
                    "source": "MusicBrainz",
                    "snapshot": snapshot,
                    "link_id": row[1],
                    "begin": link["begin"],
                    "end": link["end"],
                    "ended": link["ended"],
                    "source_credit": decode(row[7]),
                    "target_credit": decode(row[8]),
                    "attributes": attributes.get(row[1], []),
                })

                if not apply:
                    totals[scope] += 1
                    roles[role] += 1
                    continue

                new_work = None

                try:
                    with conn.transaction():
                        with conn.cursor() as cur:
                            if scope == "artist_artist":
                                target = artists[row[3]]

                                if source == target:
                                    continue

                                table = "artist_relationships"
                                columns = (
                                    "source_artist_id, target_artist_id"
                                )

                            else:
                                target = work_cache.get(row[3])

                                if target is None:
                                    mbid, title = works[row[3]]

                                    cur.execute("""
                                        INSERT INTO musical_works (
                                            musicbrainz_id, title
                                        )
                                        VALUES (%s, %s)
                                        ON CONFLICT (musicbrainz_id)
                                        DO NOTHING
                                        RETURNING work_id
                                    """, (mbid, title))

                                    result = cur.fetchone()

                                    if result is None:
                                        cur.execute("""
                                            SELECT work_id
                                            FROM musical_works
                                            WHERE musicbrainz_id = %s
                                        """, (mbid,))
                                        result = cur.fetchone()

                                    target = result[0]
                                    new_work = target

                                if scope == "artist_work":
                                    table = "artist_work_relationships"
                                    columns = "artist_id, work_id"
                                else:
                                    table = "recording_work_relationships"
                                    columns = "recording_id, work_id"

                            cur.execute(f"""
                                INSERT INTO {table} (
                                    {columns},
                                    relationship_type,
                                    relationship_type_id,
                                    source_relationship_id,
                                    metadata
                                )
                                VALUES (%s, %s, %s, %s, %s, %s)
                                ON CONFLICT (source_relationship_id)
                                DO NOTHING
                            """, (
                                source,
                                target,
                                role,
                                type_uuid,
                                int(row[0]),
                                metadata,
                            ))

                            inserted = cur.rowcount

                    if new_work is not None:
                        work_cache[row[3]] = new_work

                    totals[scope] += inserted
                    totals["already_present"] += 1 - inserted
                    roles[role] += inserted

                except Exception as exc:
                    totals["failed"] += 1
                    print(
                        f"FAILED {scope} {row[0]}: {exc}",
                        flush=True,
                    )

                if index % 5000 == 0:
                    print(
                        f"[{index:,}/{len(values):,}] {dict(totals)}",
                        flush=True,
                    )

    print("\nBULK RELATIONSHIP SUMMARY")
    print("=" * 65)

    for key, value in totals.items():
        print(f"{key:30s} {value:,}")

    print("\nRELATIONSHIP TYPES")

    for role, count in roles.most_common():
        print(f"{role:30s} {count:,}")

    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    if (ROOT / "SCHEMA_SEQUENCE").read_text().strip() != "31":
        raise RuntimeError("Unsupported dump schema")

    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("External API requests: 0")

    result = run(args.limit, args.apply)

    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
