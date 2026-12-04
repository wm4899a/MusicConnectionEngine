"""Import MusicBrainz genre hierarchy, influence and fusion relationships."""

import argparse
from collections import Counter, defaultdict
from uuid import UUID

from database.connection import get_connection

from data_pipeline.runners.import_bulk_genres import (
    BULK_ROOT,
    read_rows,
)

from data_pipeline.runners.import_instrument_relationships import (
    validate_directed_graph,
)


RELATIONSHIP_MAPPING = {
    "subgenre": ("subgenre_of", True),
    "influenced by": ("influenced_by", False),
    "fusion of": ("fusion_of", False),
}


def normalize_edge(source, target, kind):
    normalized_kind, reverse = RELATIONSHIP_MAPPING[kind]

    if reverse:
        source, target = target, source

    return source, target, normalized_kind


def load_source(root):
    schema = (root / "SCHEMA_SEQUENCE").read_text().strip()

    if schema != "31":
        raise RuntimeError(f"Unsupported schema: {schema}")

    genres = {
        row[0]: str(UUID(row[1]))
        for row in read_rows(root, "genre")
    }

    relationships = list(
        read_rows(root, "l_genre_genre")
    )

    required_links = {
        row[1] for row in relationships
    }

    definitions = {
        row[0]: {
            "name": row[6],
            "deprecated": row[12] == "t",
        }
        for row in read_rows(root, "link_type")
        if row[4] == "genre"
        and row[5] == "genre"
    }

    links = {
        row[0]: row[1]
        for row in read_rows(root, "link")
        if row[0] in required_links
    }

    candidates = {}
    totals = Counter()

    for row in relationships:
        totals["source_records"] += 1

        if len(row) != 9:
            raise ValueError("Invalid relationship column count")

        definition = definitions.get(links.get(row[1]))

        if definition is None:
            raise ValueError("Unresolved relationship type")

        kind = definition["name"]

        if definition["deprecated"]:
            totals["deprecated_records"] += 1
            continue

        if kind not in RELATIONSHIP_MAPPING:
            totals["unsupported_records"] += 1
            continue

        source = genres[row[2]]
        target = genres[row[3]]

        if source == target:
            totals["self_references"] += 1
            continue

        key = normalize_edge(source, target, kind)

        if key in candidates:
            totals["duplicate_records"] += 1
            continue

        candidates[key] = {
            "source_relationship_id": row[0],
            "source_url": (
                f"https://musicbrainz.org/genre/{key[0]}"
            ),
        }

    if not candidates:
        raise RuntimeError("Empty genre relationship source")

    totals["verified_candidates"] = len(candidates)

    return candidates, totals


def load_database(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT musicbrainz_id, genre_id, name
            FROM genres
        """)

        rows = cur.fetchall()

        genres = {
            str(mbid): genre_id
            for mbid, genre_id, _ in rows
            if mbid is not None
        }

        names = {
            genre_id: name
            for _, genre_id, name in rows
        }

        cur.execute("""
            SELECT
                source_genre_id,
                target_genre_id,
                relationship_type
            FROM genre_relationships
        """)

        existing = set(cur.fetchall())

    return genres, names, existing


def reachable(graph, start, destination):
    visited = set()
    pending = [start]

    while pending:
        node = pending.pop()

        if node == destination:
            return True

        if node in visited:
            continue

        visited.add(node)
        pending.extend(graph.get(node, set()) - visited)

    return False


def defer_hierarchy_cycles(existing, candidates):
    """Defer new subgenre edges participating in cycles."""
    validate_directed_graph(existing, "subgenre_of")

    graph = defaultdict(set)

    for source, target, kind in existing | candidates:
        if kind == "subgenre_of":
            graph[source].add(target)

    deferred = {
        (source, target, kind)
        for source, target, kind in candidates - existing
        if kind == "subgenre_of"
        and reachable(graph, target, source)
    }

    accepted = candidates - deferred

    validate_directed_graph(
        existing | accepted,
        "subgenre_of",
    )

    return accepted, deferred


def prepare_import(candidates, genres, existing):
    resolved = {}

    for (source, target, kind), evidence in candidates.items():
        if source not in genres or target not in genres:
            raise ValueError("Unresolved database genre")

        key = (genres[source], genres[target], kind)

        resolved[key] = evidence

    accepted, deferred = defer_hierarchy_cycles(
        existing,
        set(resolved),
    )

    new = accepted - existing

    inserts = [
        (*key, "MusicBrainz", resolved[key]["source_url"])
        for key in sorted(new)
    ]

    totals = {
        "existing_relationships": len(existing),
        "resolved_candidates": len(resolved),
        "already_imported": len(existing & accepted),
        "deferred_cycle_relationships": len(deferred),
        "new_relationships": len(new),
        "projected_relationships": len(existing | accepted),
    }

    return inserts, deferred, totals


def apply_import(conn, inserts):
    if not inserts:
        return 0

    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO genre_relationships (
                source_genre_id,
                target_genre_id,
                relationship_type,
                source_name,
                source_url
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (
                source_genre_id,
                target_genre_id,
                relationship_type
            ) DO NOTHING
        """, inserts)

        inserted = cur.rowcount

    if inserted != len(inserts):
        raise RuntimeError("Relationship insertion mismatch")

    return inserted


def run(apply=False):
    candidates, source_totals = load_source(BULK_ROOT)

    print("BULK GENRE RELATIONSHIP IMPORT")
    print("=" * 70)
    print("Mode:", "APPLY" if apply else "DRY RUN")

    for key, value in sorted(source_totals.items()):
        print(f"{key:42s} {value:,}")

    inserted = 0

    with get_connection() as conn:
        try:
            genres, names, existing = load_database(conn)

            inserts, deferred, totals = prepare_import(
                candidates,
                genres,
                existing,
            )

            print("\nRELATIONSHIP RECONCILIATION")

            for key, value in sorted(totals.items()):
                print(f"{key:42s} {value:,}")

            print("\nNEW RELATIONSHIP DISTRIBUTION")

            for kind, count in Counter(
                row[2] for row in inserts
            ).most_common():
                print(f"{kind:42s} {count:,}")

            print("\nDEFERRED HIERARCHY CYCLES")

            for source, target, kind in sorted(deferred):
                print(names[source], kind, names[target])

            projected = existing | {
                row[:3] for row in inserts
            }

            connected = {
                node
                for source, target, _ in projected
                for node in (source, target)
            }

            print("\nPROJECTED GENRE CONNECTIVITY")
            print(f"Connected genres: {len(connected):,}")
            print(f"Total genres: {len(names):,}")
            print(f"Coverage: {100*len(connected)/len(names):.2f}%")

            validate_directed_graph(
                projected,
                "subgenre_of",
            )

            print("PASS: Genre hierarchy is acyclic")

            if apply:
                inserted = apply_import(conn, inserts)

                after_genres, _, after = load_database(conn)

                if after_genres != genres:
                    raise RuntimeError("Genre identities changed")

                if after != projected:
                    raise RuntimeError("Relationship reconciliation failed")

                remaining, _, _ = prepare_import(
                    candidates,
                    after_genres,
                    after,
                )

                if remaining:
                    raise RuntimeError("Idempotency check failed")

                conn.commit()

                print("PASS: Existing relationships preserved")
                print("PASS: Import idempotency verified")

            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    print(f"\nDATABASE MODIFICATIONS: {inserted:,}")
    print("EXTERNAL API REQUESTS: 0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    run(apply=args.apply)


if __name__ == "__main__":
    main()