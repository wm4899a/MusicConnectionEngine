"""Backfill musical relationship attributes from MusicBrainz."""

import argparse
from collections import Counter
from pathlib import Path

from psycopg.types.json import Jsonb

from database.connection import get_connection

from data_pipeline.album_metadata.import_bulk_metadata import (
    decode,
)

from data_pipeline.musicbrainz.relationship_attributes import (
    load_relationship_attributes,
)


ROOT = Path.home() / "MusicBrainzBulk"

TABLES = (
    "artist_relationships",
    "artist_work_relationships",
    "recording_work_relationships",
)


def rows(table):
    """Stream rows from a MusicBrainz bulk source table."""
    print(f"Scanning {table}...", flush=True)

    with (ROOT / "mbdump" / table).open(
        encoding="utf-8"
    ) as file:
        for line in file:
            yield line.rstrip("\n").split("\t")


def validate_snapshot(root):
    """Validate the local bulk schema and return its snapshot."""
    schema = (root / "SCHEMA_SEQUENCE").read_text().strip()

    if schema != "31":
        raise RuntimeError(
            f"Unsupported MusicBrainz schema: {schema}"
        )

    snapshot = (root / "TIMESTAMP").read_text().strip()

    if not snapshot:
        raise RuntimeError("Missing snapshot timestamp")

    return snapshot


def validate_relationship(metadata, snapshot):
    """Validate relationship provenance and return its link ID."""
    if metadata.get("source") != "MusicBrainz":
        raise ValueError("Unexpected relationship source")

    if metadata.get("snapshot") != snapshot:
        raise ValueError("Relationship snapshot mismatch")

    link_id = metadata.get("link_id")

    if not isinstance(link_id, str) or not link_id.isdigit():
        raise ValueError("Invalid relationship link identifier")

    return link_id


def verify_source_links(reader, link_ids):
    """Ensure every requested link exists in the bulk snapshot."""
    targets = set(link_ids)

    if not targets:
        return

    verified = {
        row[0]
        for row in reader("link")
        if row[0] in targets
    }

    missing = targets - verified

    if missing:
        raise RuntimeError(
            f"{len(missing):,} unresolved source links"
        )

def load_existing_relationships(conn, snapshot):
    """Load and validate existing relationship metadata."""
    relationships = {}
    link_ids = set()

    with conn.cursor() as cur:
        for table in TABLES:
            cur.execute(f"""
                SELECT relationship_id, metadata
                FROM {table}
                ORDER BY relationship_id
            """)

            records = cur.fetchall()

            for relationship_id, metadata in records:
                link_id = validate_relationship(
                    metadata, snapshot
                )
                link_ids.add(link_id)

            relationships[table] = records

    return relationships, link_ids


def prepare_updates(relationships, attributes):
    """Prepare metadata updates without modifying existing records."""
    updates = {}
    totals = Counter()

    for table, records in relationships.items():
        updates[table] = []

        for relationship_id, metadata in records:
            link_id = metadata["link_id"]
            expected = attributes.get(link_id, [])

            totals["inspected"] += 1

            if expected:
                totals["with_attributes"] += 1
            else:
                totals["without_attributes"] += 1

            if "attributes" in metadata:
                if metadata["attributes"] == expected:
                    totals["already_current"] += 1
                else:
                    totals["conflicting_attributes"] += 1

                continue

            updates[table].append((
                Jsonb(expected),
                relationship_id,
            ))

            totals["pending_updates"] += 1

    return updates, totals

def apply_updates(conn, updates, snapshot):
    """Apply prepared attribute updates atomically."""
    updated = 0

    with conn.transaction():
        with conn.cursor() as cur:
            for table, records in updates.items():
                if table not in TABLES:
                    raise ValueError(f"Unexpected table: {table}")

                if not records:
                    continue

                cur.executemany(f"""
                    UPDATE {table}
                    SET metadata = jsonb_set(
                        metadata,
                        '{{attributes}}',
                        %s::jsonb,
                        true
                    )
                    WHERE relationship_id = %s
                    AND NOT (metadata ? 'attributes')
                    AND metadata->>'snapshot' = %s
                """, [
                    (attributes, relationship_id, snapshot)
                    for attributes, relationship_id in records
                ])

                if cur.rowcount != len(records):
                    raise RuntimeError(
                        f"Unexpected update count for {table}"
                    )

                updated += cur.rowcount

    return updated


def run(apply=False):
    """Execute a dry run or apply relationship enrichment."""
    snapshot = validate_snapshot(ROOT)

    print("Mode:", "APPLY" if apply else "DRY RUN")
    print("Snapshot:", snapshot)
    print("External API requests: 0")

    with get_connection() as conn:
        relationships, link_ids = load_existing_relationships(
            conn, snapshot
        )

        print(f"Distinct source links: {len(link_ids):,}")

        verify_source_links(rows, link_ids)

        attributes = load_relationship_attributes(
            rows, link_ids, decode
        )

        updates, totals = prepare_updates(
            relationships, attributes
        )

        print("\nRELATIONSHIP ATTRIBUTE BACKFILL")
        print("=" * 65)

        for key, value in sorted(totals.items()):
            print(f"{key:30s} {value:,}")

        if totals["conflicting_attributes"]:
            raise RuntimeError(
                "Conflicting existing attributes detected. "
                "No updates applied."
            )

        totals["updated"] = 0

        if apply:
            totals["updated"] = apply_updates(
                conn, updates, snapshot
            )

            conn.commit()

        print(
            f"\nDATABASE MODIFICATIONS: "
            f"{totals['updated']:,}"
        )
        print("EXTERNAL API REQUESTS: 0")

    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply updates; defaults to dry run.",
    )

    args = parser.parse_args()

    run(apply=args.apply)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())