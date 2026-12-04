"""Validate and import the comparative historical ontology."""

import argparse
import csv
import re

from graphlib import TopologicalSorter, CycleError
from pathlib import Path

from database.connection import get_connection


DEFAULT_DIRECTORY = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "historical"
)

CONDITION_FIELDS = (
    "condition_key",
    "label",
    "definition",
    "ontology_version",
)

RELATIONSHIP_FIELDS = (
    "child_condition_key",
    "parent_condition_key",
    "relationship_type",
    "rationale",
)


def read_manifest(path, fields):
    """Read a CSV manifest with a strict schema."""

    with Path(path).open(
        encoding="utf-8", newline=""
    ) as handle:

        reader = csv.DictReader(handle)

        if tuple(reader.fieldnames or ()) != fields:
            raise ValueError(f"Invalid CSV header: {path}")

        rows = []

        for row in reader:

            if None in row or any(
                value is None or not value.strip()
                for value in row.values()
            ):
                raise ValueError(
                    f"Invalid row at line {reader.line_num}"
                )

            rows.append({
                key: value.strip()
                for key, value in row.items()
            })

        return rows


def validate_ontology(conditions, relationships):
    """Validate identities, endpoints and hierarchy integrity."""

    graph = {}

    for row in conditions:

        key = row["condition_key"]

        if not re.fullmatch(r"[a-z][a-z0-9_]*", key):
            raise ValueError(f"Invalid condition key: {key}")

        if key in graph:
            raise ValueError(f"Duplicate condition: {key}")

        if not all(
            row[field].strip()
            for field in CONDITION_FIELDS
        ):
            raise ValueError("Empty condition field")

        graph[key] = set()

    for row in relationships:

        child = row["child_condition_key"]
        parent = row["parent_condition_key"]

        if child not in graph or parent not in graph:
            raise ValueError(
                f"Unknown relationship endpoint: {child}, {parent}"
            )

        if child == parent:
            raise ValueError("Self-referencing condition")

        if row["relationship_type"] != "is_a":
            raise ValueError("Unsupported relationship type")

        if not row["rationale"].strip():
            raise ValueError("Missing relationship rationale")

        if parent in graph[child]:
            raise ValueError("Duplicate condition relationship")

        graph[child].add(parent)

    try:
        list(TopologicalSorter(graph).static_order())

    except CycleError as exc:
        raise ValueError(
            "Historical ontology contains a cycle"
        ) from exc

    return graph


def load_manifests(directory=DEFAULT_DIRECTORY):
    """Load and validate both ontology manifests."""

    directory = Path(directory)

    conditions = read_manifest(
        directory / "historical_conditions.csv",
        CONDITION_FIELDS,
    )

    relationships = read_manifest(
        directory / "historical_condition_relationships.csv",
        RELATIONSHIP_FIELDS,
    )

    validate_ontology(conditions, relationships)

    return conditions, relationships


def merge_records(existing, incoming, identity_fields):
    """Preserve stored records and reject silent definition changes."""

    merged = {
        tuple(row[field] for field in identity_fields): row
        for row in existing
    }

    additions = []

    for row in incoming:

        identity = tuple(
            row[field] for field in identity_fields
        )

        if identity in merged:

            if merged[identity] != row:
                raise ValueError(
                    f"Existing ontology record differs: {identity}"
                )

        else:
            merged[identity] = row
            additions.append(row)

    return list(merged.values()), additions


def persist_ontology(cur, conditions, relationships):
    """Validate the combined ontology before inserting new records."""

    validate_ontology(conditions, relationships)

    cur.execute("""
        LOCK TABLE
            historical_conditions,
            historical_condition_relationships
        IN SHARE ROW EXCLUSIVE MODE
    """)

    cur.execute("""
        SELECT condition_key, label, definition, ontology_version
        FROM historical_conditions
    """)

    existing_conditions = [
        dict(zip(CONDITION_FIELDS, row))
        for row in cur.fetchall()
    ]

    cur.execute("""
        SELECT
            child_condition_key,
            parent_condition_key,
            relationship_type,
            rationale
        FROM historical_condition_relationships
    """)

    existing_relationships = [
        dict(zip(RELATIONSHIP_FIELDS, row))
        for row in cur.fetchall()
    ]

    combined_conditions, new_conditions = merge_records(
        existing_conditions,
        conditions,
        ("condition_key",),
    )

    combined_relationships, new_relationships = merge_records(
        existing_relationships,
        relationships,
        (
            "child_condition_key",
            "parent_condition_key",
            "relationship_type",
        ),
    )

    validate_ontology(
        combined_conditions,
        combined_relationships,
    )

    for row in new_conditions:
        cur.execute("""
            INSERT INTO historical_conditions (
                condition_key,
                label,
                definition,
                ontology_version
            )
            VALUES (%s, %s, %s, %s)
        """, tuple(row[field] for field in CONDITION_FIELDS))

    for row in new_relationships:
        cur.execute("""
            INSERT INTO historical_condition_relationships (
                child_condition_key,
                parent_condition_key,
                relationship_type,
                rationale
            )
            VALUES (%s, %s, %s, %s)
        """, tuple(row[field] for field in RELATIONSHIP_FIELDS))

    return {
        "conditions_loaded": len(conditions),
        "relationships_loaded": len(relationships),
        "new_conditions": len(new_conditions),
        "new_relationships": len(new_relationships),
        "total_conditions": len(combined_conditions),
        "total_relationships": len(combined_relationships),
    }


def run_import(directory=DEFAULT_DIRECTORY, apply=False):
    """Import atomically, rolling back by default."""

    conditions, relationships = load_manifests(directory)

    with get_connection() as conn:
        try:
            with conn.cursor() as cur:

                summary = persist_ontology(
                    cur, conditions, relationships
                )

            if apply:
                conn.commit()
            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    return summary


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--directory",
        type=Path,
        default=DEFAULT_DIRECTORY,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    summary = run_import(
        directory=args.directory,
        apply=args.apply,
    )

    print("\nHISTORICAL ONTOLOGY IMPORT")
    print("=" * 65)

    for key, value in summary.items():
        print(f"{key:<30} {value:>8,}")

    print(
        "\nTRANSACTION COMMITTED"
        if args.apply
        else "\nDRY RUN: TRANSACTION ROLLED BACK"
    )


if __name__ == "__main__":
    main()
