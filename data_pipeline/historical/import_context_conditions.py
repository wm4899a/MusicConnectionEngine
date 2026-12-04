"""Import reviewed historical context-condition assignments."""

import argparse
import re

from pathlib import Path
from urllib.parse import urlparse

from database.connection import get_connection

from data_pipeline.historical.import_conditions import (
    DEFAULT_DIRECTORY,
    read_manifest,
)


DEFAULT_MANIFEST = (
    DEFAULT_DIRECTORY / "historical_context_conditions.csv"
)

FIELDS = (
    "context_wikidata_id",
    "context_type",
    "condition_key",
    "review_status",
    "rationale",
    "source_name",
    "source_url",
)

REVIEW_STATUSES = {
    "pending",
    "approved",
    "rejected",
}


def validate_assignments(rows):
    """Validate assignment identities and source metadata."""

    seen = set()

    for row in rows:

        if not all(row[field].strip() for field in FIELDS):
            raise ValueError("Empty assignment field")

        if not re.fullmatch(
            r"Q[1-9][0-9]*", row["context_wikidata_id"]
        ):
            raise ValueError("Invalid Wikidata identity")

        if not re.fullmatch(
            r"[a-z][a-z0-9_]*", row["condition_key"]
        ):
            raise ValueError("Invalid condition key")

        if row["review_status"] not in REVIEW_STATUSES:
            raise ValueError("Invalid review status")

        url = urlparse(row["source_url"])

        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError("Invalid source URL")

        identity = tuple(row[field] for field in FIELDS[:3])

        if identity in seen:
            raise ValueError("Duplicate context-condition assignment")

        seen.add(identity)

    return rows


def load_assignments(path=DEFAULT_MANIFEST):
    """Load and validate the assignment manifest."""

    return validate_assignments(
        read_manifest(path, FIELDS)
    )


def validate_context_approval(context_status, assignment_status):
    """Prevent approved assignments to unapproved contexts."""

    if (
        assignment_status == "approved"
        and context_status != "approved"
    ):
        raise ValueError(
            "Approved assignment requires an approved context"
        )


def persist_assignments(cur, rows):
    """Persist assignments without silently changing reviewed records."""

    validate_assignments(rows)

    cur.execute("""
        LOCK TABLE
            historical_context_registry,
            historical_conditions
        IN SHARE MODE
    """)

    cur.execute("""
        LOCK TABLE historical_context_conditions
        IN SHARE ROW EXCLUSIVE MODE
    """)

    inserted = 0
    unchanged = 0

    for row in rows:

        cur.execute("""
            SELECT r.entity_id, r.review_status
            FROM historical_context_registry r
            JOIN historical_entities e
                ON e.entity_id = r.entity_id
            WHERE e.wikidata_id = %s
              AND r.context_type = %s
        """, (
            row["context_wikidata_id"],
            row["context_type"],
        ))

        context = cur.fetchone()

        if context is None:
            raise ValueError("Unknown historical context")

        entity_id, context_status = context

        validate_context_approval(
            context_status,
            row["review_status"],
        )

        cur.execute("""
            SELECT condition_key
            FROM historical_conditions
            WHERE condition_key = %s
        """, (row["condition_key"],))

        if cur.fetchone() is None:
            raise ValueError("Unknown historical condition")

        identity = (
            entity_id,
            row["context_type"],
            row["condition_key"],
        )

        metadata = tuple(
            row[field] for field in FIELDS[3:]
        )

        cur.execute("""
            SELECT
                review_status,
                rationale,
                source_name,
                source_url
            FROM historical_context_conditions
            WHERE context_entity_id = %s
              AND context_type = %s
              AND condition_key = %s
        """, identity)

        existing = cur.fetchone()

        if existing is not None:

            if tuple(existing) != metadata:
                raise ValueError(
                    f"Existing assignment differs: {identity}"
                )

            unchanged += 1
            continue

        cur.execute("""
            INSERT INTO historical_context_conditions (
                context_entity_id,
                context_type,
                condition_key,
                review_status,
                rationale,
                source_name,
                source_url
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, identity + metadata)

        inserted += 1

    return {
        "assignments_loaded": len(rows),
        "new_assignments": inserted,
        "unchanged_assignments": unchanged,
    }


def run_import(path=DEFAULT_MANIFEST, apply=False):
    """Import assignments atomically."""

    rows = load_assignments(path)

    with get_connection() as conn:
        try:
            with conn.cursor() as cur:
                summary = persist_assignments(cur, rows)

            if apply:
                conn.commit()
            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
    )

    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    summary = run_import(args.manifest, args.apply)

    print("\nHISTORICAL CONTEXT-CONDITION IMPORT")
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
