"""Import verified instrument relationships from cached MusicBrainz data."""

import argparse
import json

from collections import Counter, defaultdict, deque
from pathlib import Path
from uuid import UUID

from database.connection import get_connection

from data_pipeline.album_metadata.repository import (
    upsert_instrument_relationship,
)


CACHE_PATH = Path(
    "data_pipeline/data/instruments/instrument_ontology.json"
)

BULK_ROOT = Path.home() / "MusicBrainzBulk"

BULK_RELATIONSHIP_MAPPING = {
    "subtype": ("subtype_of", True),
    "derivation": ("derived_from", True),
    "parts": ("part_of", True),
    "hybrid of": ("hybrid_of", False),
    "related to": ("related_to", False),
}

ALLOWED_TYPES = {
    "subtype_of",
    "derived_from",
    "related_to",
    "part_of",
    "hybrid_of",
}

DIRECTED_TYPES = (
    "subtype_of",
    "derived_from",
    "part_of",
    "hybrid_of",
)

# Preserve these source relationships for semantic review.
DEFERRED_RELATIONSHIPS = {
    (
        "95b0c3d2-9606-4ef5-a019-9b7437f3adda",
        "75b8297f-d9fe-455d-85cf-d62843f14da5",
        "derived_from",
    ): "Keyboard and electric piano derivation requires review",

    (
        "4a29230c-5ab5-4eff-ac59-4a253f3561a0",
        "b975e1d8-8508-436b-a5ac-9c4116fd195d",
        "derived_from",
    ): "Synthesizer and analog synthesizer derivation requires review",

    (
        "a26a663e-3add-42e1-ac07-ce289d5f330a",
        "580a5cdd-920a-43f9-bb0a-981cf357d96c",
        "part_of",
    ): (
        "Circular part-of relationship: gamelan and gendèr; "
        "MusicBrainz source relationship 1663 requires review"
    ),
}


def normalize_relationship(row):
    """Validate cached relationship identities and provenance."""
    source = str(UUID(row["source_musicbrainz_id"]))
    target = str(UUID(row["target_musicbrainz_id"]))
    kind = row["relationship_type"]

    if source == target:
        raise ValueError("Instrument self-reference")

    if kind not in ALLOWED_TYPES:
        raise ValueError(
            f"Unsupported relationship type: {kind}"
        )

    valid_urls = {
        f"https://musicbrainz.org/instrument/{source}",
        f"https://musicbrainz.org/instrument/{target}",
    }

    if row.get("source_name") != "MusicBrainz":
        raise ValueError("Invalid relationship source")

    if row.get("source_url") not in valid_urls:
        raise ValueError("Invalid relationship source URL")

    if kind == "related_to":
        source, target = sorted((source, target))

    return {
        "source_musicbrainz_id": source,
        "target_musicbrainz_id": target,
        "relationship_type": kind,
        "source_name": "MusicBrainz",
        "source_url": row["source_url"],
    }


def relationship_key(row):
    """Return a canonical relationship identity."""
    return (
        row["source_musicbrainz_id"],
        row["target_musicbrainz_id"],
        row["relationship_type"],
    )


def load_relationships(path):
    """Load verified candidates and retain deferred statements."""
    cache = json.loads(
        path.read_text(encoding="utf-8")
    )

    candidates = {}
    deferred = {}
    totals = Counter()

    for section in (
        "resolved_relationships",
        "external_relationships",
    ):
        for raw in cache[section]:
            totals["source_records"] += 1

            row = normalize_relationship(raw)
            key = relationship_key(row)

            if key in DEFERRED_RELATIONSHIPS:
                deferred[key] = {
                    **row,
                    "reason": DEFERRED_RELATIONSHIPS[key],
                }

                totals["deferred_records"] += 1
                continue

            if key in candidates:
                totals["duplicate_candidates"] += 1
                continue

            candidates[key] = row

    if not candidates:
        raise RuntimeError("Empty relationship candidate set")

    totals["verified_candidates"] = len(candidates)
    totals["deferred_relationships"] = len(deferred)

    return candidates, deferred, totals

def read_bulk_rows(root, table):
    """Read tab-separated MusicBrainz source records."""
    with (root / "mbdump" / table).open(
        encoding="utf-8"
    ) as file:
        for line in file:
            yield line.rstrip("\n").split("\t")


def load_bulk_relationships(root):
    """Load instrument relationships from a bulk snapshot."""
    schema = (root / "SCHEMA_SEQUENCE").read_text().strip()

    if schema != "31":
        raise RuntimeError(
            f"Unsupported MusicBrainz schema: {schema}"
        )

    instruments = {
        row[0]: str(UUID(row[1]))
        for row in read_bulk_rows(root, "instrument")
    }

    relationships = list(
        read_bulk_rows(root, "l_instrument_instrument")
    )

    required_links = {
        row[1] for row in relationships
    }

    links = {
        row[0]: row[1]
        for row in read_bulk_rows(root, "link")
        if row[0] in required_links
    }

    link_types = {
        row[0]: {
            "name": row[6],
            "deprecated": row[12] == "t",
        }
        for row in read_bulk_rows(root, "link_type")
        if row[4] == "instrument"
        and row[5] == "instrument"
    }

    candidates = {}
    deferred = {}
    totals = Counter()

    for raw in relationships:
        totals["source_records"] += 1

        if len(raw) != 9:
            raise ValueError(
                "Unexpected instrument relationship column count"
            )

        link_id = raw[1]
        source = instruments.get(raw[2])
        target = instruments.get(raw[3])

        if source is None or target is None:
            raise ValueError("Unresolved bulk instrument identity")

        definition = link_types.get(
            links.get(link_id)
        )

        if definition is None:
            raise ValueError(
                f"Unresolved bulk relationship type: {link_id}"
            )

        source_kind = definition["name"]

        if (
            definition["deprecated"]
            or source_kind not in BULK_RELATIONSHIP_MAPPING
        ):
            deferred[("bulk", raw[0])] = {
                "source_musicbrainz_id": source,
                "target_musicbrainz_id": target,
                "source_relationship_type": source_kind,
                "source_relationship_id": raw[0],
                "source_link_id": link_id,
                "raw_record": raw,
                "reason": (
                    f"Unsupported or deprecated source type: "
                    f"{source_kind}"
                ),
            }

            totals["deferred_records"] += 1
            continue

        kind, reverse = BULK_RELATIONSHIP_MAPPING[
            source_kind
        ]

        if reverse:
            source, target = target, source

        row = normalize_relationship({
            "source_musicbrainz_id": source,
            "target_musicbrainz_id": target,
            "relationship_type": kind,
            "source_name": "MusicBrainz",
            "source_url": (
                f"https://musicbrainz.org/instrument/{source}"
            ),
        })

        key = relationship_key(row)

        if key in DEFERRED_RELATIONSHIPS:
            deferred[key] = {
                **row,
                "source_relationship_id": raw[0],
                "source_link_id": link_id,
                "raw_record": raw,
                "reason": DEFERRED_RELATIONSHIPS[key],
            }

            totals["deferred_records"] += 1
            continue

        if key in candidates:
            totals["duplicate_candidates"] += 1
            continue

        candidates[key] = row

    if not candidates:
        raise RuntimeError("Empty bulk relationship candidate set")

    totals["verified_candidates"] = len(candidates)
    totals["deferred_relationships"] = len(deferred)

    return candidates, deferred, totals

def load_database_state(conn):
    """Retrieve instrument identities and existing relationships."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT musicbrainz_id, instrument_id
            FROM instruments
        """)

        instruments = {
            str(mbid): instrument_id
            for mbid, instrument_id in cur.fetchall()
        }

        cur.execute("""
            SELECT source_instrument_id,
                   target_instrument_id,
                   relationship_type
            FROM instrument_relationships
        """)

        existing = set(cur.fetchall())

    return instruments, existing


def validate_directed_graph(relationships, kind):
    """Reject cycles within a directed relationship type."""
    graph = defaultdict(set)
    indegree = defaultdict(int)
    nodes = set()

    for source, target, relation in relationships:
        if relation != kind:
            continue

        nodes.update((source, target))

        if target not in graph[source]:
            graph[source].add(target)
            indegree[target] += 1

    queue = deque(
        node for node in nodes
        if indegree[node] == 0
    )

    visited = set()

    while queue:
        node = queue.popleft()
        visited.add(node)

        for target in graph[node]:
            indegree[target] -= 1

            if indegree[target] == 0:
                queue.append(target)

    if visited != nodes:
        raise ValueError(
            f"Cycle detected in {kind}: "
            f"{len(nodes - visited)} blocked nodes"
        )


def connected_instruments(relationships):
    """Identify instruments participating in relationships."""
    return {
        node
        for source, target, _ in relationships
        for node in (source, target)
    }


def prepare_import(candidates, instruments, existing):
    """Resolve candidate identities and validate projected graph."""
    resolved = {}
    totals = Counter()

    for row in candidates.values():
        source = instruments.get(
            row["source_musicbrainz_id"]
        )

        target = instruments.get(
            row["target_musicbrainz_id"]
        )

        kind = row["relationship_type"]

        if source is None or target is None:
            raise ValueError(
                f"Unresolved relationship endpoint: {row}"
            )

        if source == target:
            raise ValueError("Resolved instrument self-reference")

        if kind == "related_to":
            source, target = sorted((source, target))

        key = (source, target, kind)

        resolved[key] = {
            "source_id": source,
            "target_id": target,
            "relationship_type": kind,
            "source_url": row["source_url"],
        }

    resolved_keys = set(resolved)

    new = resolved_keys - existing
    projected = existing | resolved_keys

    for kind in ("subtype_of", "derived_from"):
        validate_directed_graph(projected, kind)

    before = connected_instruments(existing)
    after = connected_instruments(projected)

    totals.update({
        "existing_relationships": len(existing),
        "resolved_candidates": len(resolved),
        "already_imported": len(existing & resolved_keys),
        "new_relationships": len(new),
        "existing_not_reproduced": len(
            existing - resolved_keys
        ),
        "projected_relationships": len(projected),
        "existing_connected_instruments": len(before),
        "newly_connected_instruments": len(after - before),
        "projected_connected_instruments": len(after),
    })

    for _, _, kind in new:
        totals[f"new_{kind}"] += 1

    inserts = [
        resolved[key]
        for key in sorted(new)
    ]

    return inserts, totals

def apply_import(conn, inserts):
    """Insert and validate instrument relationships atomically."""
    inserted = 0

    with conn.transaction():
        _, before = load_database_state(conn)

        with conn.cursor() as cur:
            for row in inserts:
                success = upsert_instrument_relationship(
                    cur,
                    row["source_id"],
                    row["target_id"],
                    row["relationship_type"],
                    row["source_url"],
                )

                if not success:
                    raise RuntimeError(
                        f"Unexpected relationship conflict: {row}"
                    )

                inserted += 1

        _, after = load_database_state(conn)

        expected = before | {
            (
                row["source_id"],
                row["target_id"],
                row["relationship_type"],
            )
            for row in inserts
        }

        if after != expected:
            raise RuntimeError(
                "Post-import relationship reconciliation failed"
            )

        for kind in DIRECTED_TYPES:
            validate_directed_graph(after, kind)

        if inserted != len(inserts):
            raise RuntimeError(
                "Unexpected relationship insertion count"
            )

    return inserted

def run(apply=False, bulk=False):
    """Preview or apply instrument relationships."""
    print("Mode:", "APPLY" if apply else "DRY RUN")
    print("Source:", "BULK SNAPSHOT" if bulk else "CACHE")

    if bulk:
        candidates, deferred, source_totals = (
            load_bulk_relationships(BULK_ROOT)
        )
    else:
        candidates, deferred, source_totals = (
            load_relationships(CACHE_PATH)
        )

    print("\nSOURCE VALIDATION")
    print("=" * 65)

    for key, value in sorted(source_totals.items()):
        print(f"{key:40s} {value:,}")

    with get_connection() as conn:
        instruments, existing = load_database_state(conn)

        inserts, totals = prepare_import(
            candidates,
            instruments,
            existing,
        )

        print("\nRELATIONSHIP IMPORT")
        print("=" * 65)

        for key, value in sorted(totals.items()):
            print(f"{key:40s} {value:,}")

        print("\nDEFERRED RELATIONSHIPS")

        for row in deferred.values():
            print(row["reason"])

        print("\nDIRECTED GRAPH VALIDATION")

        for kind in DIRECTED_TYPES:
            print(f"PASS: {kind} graph is acyclic")

        inserted = 0

        if apply and inserts:
            inserted = apply_import(conn, inserts)
            conn.commit()

        print(f"\nInserted relationships: {inserted:,}")
        print("DATABASE MODIFICATIONS:", inserted)
        print("EXTERNAL API REQUESTS: 0")

    return {
        **source_totals,
        **totals,
        "inserted": inserted,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply import; defaults to dry run.",
    )

    parser.add_argument(
        "--bulk",
        action="store_true",
        help="Use the local MusicBrainz bulk snapshot.",
    )

    args = parser.parse_args()

    run(
        apply=args.apply,
        bulk=args.bulk,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())