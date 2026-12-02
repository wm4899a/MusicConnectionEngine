"""Bulk genre vocabulary and Wikidata identity enrichment."""

import argparse
from collections import Counter
from pathlib import Path
from uuid import UUID

from database.connection import get_connection

from data_pipeline.album_metadata.import_bulk_metadata import decode
from data_pipeline.musicbrainz.aliases import normalize_alias_name
from data_pipeline.musicbrainz.external_ids import (
    extract_wikidata_id,
    partition_identity_mappings,
)


BULK_ROOT = Path.home() / "MusicBrainzBulk"


def read_rows(root, table):
    with (root / "mbdump" / table).open(
        encoding="utf-8"
    ) as file:
        for line in file:
            yield line.rstrip("\n").split("\t")


def load_source(root):
    schema = (root / "SCHEMA_SEQUENCE").read_text().strip()

    if schema != "31":
        raise RuntimeError(f"Unsupported schema: {schema}")

    genres = {}
    source_ids = {}

    for row in read_rows(root, "genre"):
        if len(row) != 6:
            raise ValueError("Invalid genre column count")

        source_id = row[0]
        mbid = str(UUID(row[1]))
        name = decode(row[2])

        if source_id in source_ids or mbid in genres:
            raise ValueError("Duplicate genre identity")

        if not name or not name.strip() or len(name) > 255:
            raise ValueError("Invalid genre name")

        source_ids[source_id] = mbid
        genres[mbid] = name

    if not genres:
        raise RuntimeError("Empty genre source")

    url_relationships = list(
        read_rows(root, "l_genre_url")
    )

    genre_relationships = list(
        read_rows(root, "l_genre_genre")
    )

    required_links = {
        row[1]
        for row in url_relationships + genre_relationships
    }

    definitions = {
        row[0]: {
            "entity0": row[4],
            "entity1": row[5],
            "name": row[6],
            "forward": row[8],
            "reverse": row[9],
            "deprecated": row[12] == "t",
        }
        for row in read_rows(root, "link_type")
    }

    links = {
        row[0]: definitions[row[1]]
        for row in read_rows(root, "link")
        if row[0] in required_links
    }

    wikidata_relationships = [
        row for row in url_relationships
        if links[row[1]]["name"] == "wikidata"
        and not links[row[1]]["deprecated"]
        and links[row[1]]["entity0"] == "genre"
        and links[row[1]]["entity1"] == "url"
    ]

    required_urls = {
        row[3] for row in wikidata_relationships
    }

    urls = {
        row[0]: decode(row[2])
        for row in read_rows(root, "url")
        if row[0] in required_urls
    }

    pairs = [
        (
            source_ids[row[2]],
            extract_wikidata_id(urls[row[3]]),
        )
        for row in wikidata_relationships
    ]

    mappings, deferred = partition_identity_mappings(
        pairs
    )

    print("\nGENRE RELATIONSHIP SOURCE INVENTORY")
    print("=" * 65)

    relationship_counts = Counter()
    examples = {}

    for row in genre_relationships:
        definition = links[row[1]]

        if (
            definition["entity0"] != "genre"
            or definition["entity1"] != "genre"
        ):
            raise ValueError("Unexpected relationship type")

        kind = definition["name"]
        relationship_counts[kind] += 1

        samples = examples.setdefault(kind, [])

        if len(samples) < 3:
            samples.append((
                genres[source_ids[row[2]]],
                definition["forward"],
                genres[source_ids[row[3]]],
            ))

    for kind, count in relationship_counts.most_common():
        print(f"\n{kind}: {count:,}")

        for source, phrase, target in examples[kind]:
            print(f"  {source} -- [{phrase}] --> {target}")

    return genres, mappings, deferred


def load_database(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT
                g.genre_id,
                g.musicbrainz_id,
                g.name,
                e.external_id
            FROM genres g
            LEFT JOIN genre_external_ids e
                ON e.genre_id = g.genre_id
                AND e.source = 'wikidata'
        """)

        rows = cur.fetchall()

    if any(mbid is None for _, mbid, _, _ in rows):
        raise RuntimeError(
            "Unmapped database genre requires reconciliation"
        )

    return {
        str(mbid): (genre_id, name, qid)
        for genre_id, mbid, name, qid in rows
    }


def prepare_import(genres, mappings, database):
    new_genres = []
    new_mappings = []
    conflicts = []

    names = {
        normalize_alias_name(name): mbid
        for mbid, (_, name, _) in database.items()
    }

    qid_owners = {
        qid: mbid
        for mbid, (_, _, qid) in database.items()
        if qid
    }

    for mbid, name in genres.items():
        if mbid in database:
            continue

        key = normalize_alias_name(name)

        if key in names and names[key] != mbid:
            raise ValueError(
                f"Genre name collision: {name}"
            )

        names[key] = mbid
        new_genres.append((mbid, name))

    for mbid, qid in mappings.items():
        if mbid not in genres:
            raise ValueError("Unknown source genre")

        existing = database.get(mbid)

        if existing and existing[2]:
            if existing[2] != qid:
                conflicts.append((
                    mbid,
                    existing[2],
                    qid,
                    "existing_mapping_conflict",
                ))

            continue

        owner = qid_owners.get(qid)

        if owner is not None and owner != mbid:
            conflicts.append((
                mbid,
                None,
                qid,
                "shared_database_qid",
            ))
            continue

        new_mappings.append((mbid, qid))
        qid_owners[qid] = mbid

    return new_genres, new_mappings, conflicts


def apply_import(conn, genres, mappings):
    with conn.cursor() as cur:
        if genres:
            cur.executemany("""
                INSERT INTO genres (
                    musicbrainz_id,
                    name
                )
                VALUES (%s, %s)
            """, genres)

            if cur.rowcount != len(genres):
                raise RuntimeError(
                    "Genre insertion count mismatch"
                )

        if mappings:
            cur.executemany("""
                INSERT INTO genre_external_ids (
                    genre_id,
                    source,
                    external_id
                )
                SELECT
                    genre_id,
                    'wikidata',
                    %s
                FROM genres
                WHERE musicbrainz_id = %s
            """, [
                (qid, mbid)
                for mbid, qid in mappings
            ])

            if cur.rowcount != len(mappings):
                raise RuntimeError(
                    "Wikidata insertion count mismatch"
                )


def run(apply=False):
    genres, mappings, deferred = load_source(BULK_ROOT)

    print("\nGENRE ENRICHMENT")
    print("=" * 65)
    print("Mode:", "APPLY" if apply else "DRY RUN")

    with get_connection() as conn:
        try:
            before = load_database(conn)

            new_genres, new_mappings, conflicts = (
                prepare_import(genres, mappings, before)
            )

            existing_qids = sum(
                qid is not None
                for _, _, qid in before.values()
            )

            print(f"Source genres: {len(genres):,}")
            print(f"Existing genres: {len(before):,}")
            print(f"New genres: {len(new_genres):,}")
            print(f"Existing QIDs: {existing_qids:,}")
            print(f"New QIDs: {len(new_mappings):,}")

            print(
                f"Projected genres: "
                f"{len(before) + len(new_genres):,}"
            )

            print(
                f"Projected QIDs: "
                f"{existing_qids + len(new_mappings):,}"
            )

            print("\nDEFERRED SOURCE MAPPINGS")

            for mbid, details in deferred.items():
                print(genres[mbid], details)

            print("\nDATABASE MAPPING CONFLICTS")

            for mbid, old, new, reason in conflicts:
                print(genres[mbid], old, new, reason)

            if apply:
                apply_import(
                    conn,
                    new_genres,
                    new_mappings,
                )

                after = load_database(conn)

                expected_names = {
                    mbid: name
                    for mbid, (_, name, _) in before.items()
                }

                expected_names.update(dict(new_genres))

                expected_qids = {
                    mbid: qid
                    for mbid, (_, _, qid) in before.items()
                    if qid
                }

                expected_qids.update(dict(new_mappings))

                actual_names = {
                    mbid: name
                    for mbid, (_, name, _) in after.items()
                }

                actual_qids = {
                    mbid: qid
                    for mbid, (_, _, qid) in after.items()
                    if qid
                }

                if actual_names != expected_names:
                    raise RuntimeError(
                        "Genre reconciliation failed"
                    )

                if actual_qids != expected_qids:
                    raise RuntimeError(
                        "Wikidata reconciliation failed"
                    )

                if any(
                    after[mbid][0] != row[0]
                    for mbid, row in before.items()
                ):
                    raise RuntimeError(
                        "Existing genre IDs changed"
                    )

                remaining_genres, remaining_qids, _ = (
                    prepare_import(
                        genres, mappings, after
                    )
                )

                if remaining_genres or remaining_qids:
                    raise RuntimeError(
                        "Idempotency validation failed"
                    )

                conn.commit()

                print("\nPASS: Existing identities preserved")
                print("PASS: All mappings reconciled")
                print("PASS: Import idempotency verified")

            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    modifications = (
        len(new_genres) + len(new_mappings)
        if apply else 0
    )

    print(f"\nDATABASE MODIFICATIONS: {modifications:,}")
    print("EXTERNAL API REQUESTS: 0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    run(apply=args.apply)


if __name__ == "__main__":
    main()