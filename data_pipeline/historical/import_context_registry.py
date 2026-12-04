import argparse
import csv
import re

from pathlib import Path

from database.connection import get_connection


DEFAULT_MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "historical"
    / "context_manifest.csv"
)

CONTEXT_TYPES = frozenset({
    "historical_event",
    "historical_period",
    "social_movement",
    "political_movement",
    "cultural_movement",
    "migration",
    "musical_event",
    "musical_movement",
    "historical_process",
})

REVIEW_STATUSES = frozenset({
    "pending",
    "approved",
    "rejected",
})

REQUIRED_FIELDS = frozenset({
    "wikidata_id",
    "context_type",
    "review_status",
    "rationale",
    "source_name",
    "source_url",
})


def load_context_manifest(path=DEFAULT_MANIFEST):
    """Load and validate historical context classifications."""

    entries = []
    seen = set()

    with Path(path).open(
        encoding="utf-8",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        if (
            not reader.fieldnames
            or set(reader.fieldnames) != REQUIRED_FIELDS
            or len(reader.fieldnames) != len(REQUIRED_FIELDS)
        ):
            raise ValueError("Invalid context manifest columns.")

        for line_number, raw in enumerate(reader, start=2):

            if None in raw or any(
                value is None for value in raw.values()
            ):
                raise ValueError(
                    f"Malformed manifest row: {line_number}"
                )

            row = {
                key: value.strip()
                for key, value in raw.items()
            }

            qid = row["wikidata_id"]
            context_type = row["context_type"]
            status = row["review_status"]

            if not re.fullmatch(r"Q[1-9][0-9]*", qid):
                raise ValueError(
                    f"Invalid Wikidata identity: {qid}"
                )

            if context_type not in CONTEXT_TYPES:
                raise ValueError(
                    f"Invalid context type: {context_type}"
                )

            if status not in REVIEW_STATUSES:
                raise ValueError(
                    f"Invalid review status: {status}"
                )

            if not row["rationale"]:
                raise ValueError(
                    f"Missing rationale: {qid}"
                )

            if status == "approved" and not (
                row["source_name"] and row["source_url"]
            ):
                raise ValueError(
                    f"Approved context requires sources: {qid}"
                )

            identity = (qid, context_type)

            if identity in seen:
                raise ValueError(
                    f"Duplicate context classification: {identity}"
                )

            seen.add(identity)

            row["source_name"] = row["source_name"] or None
            row["source_url"] = row["source_url"] or None

            entries.append(row)

    return entries


def resolve_context_entities(cur, entries):
    """Resolve Wikidata identities to local entity IDs."""

    if not entries:
        return []

    qids = sorted({
        entry["wikidata_id"]
        for entry in entries
    })

    cur.execute("""
        SELECT wikidata_id, entity_id
        FROM historical_entities
        WHERE wikidata_id = ANY(%s)
    """, (qids,))

    entity_ids = dict(cur.fetchall())

    missing = set(qids) - set(entity_ids)

    if missing:
        raise ValueError(
            "Unresolved historical entities: "
            + ", ".join(sorted(missing))
        )

    return [
        {
            **entry,
            "entity_id": entity_ids[
                entry["wikidata_id"]
            ],
        }
        for entry in entries
    ]


def persist_context_registry(cur, entries):
    """Persist reviewed context classifications."""

    resolved = resolve_context_entities(cur, entries)

    if not resolved:
        return {
            "manifest_entries": 0,
            "persisted_entries": 0,
            "preserved_review_decisions": 0,
        }

    cur.executemany("""
        INSERT INTO historical_context_registry (
            entity_id,
            context_type,
            review_status,
            rationale,
            source_name,
            source_url
        )
        VALUES (
            %(entity_id)s,
            %(context_type)s,
            %(review_status)s,
            %(rationale)s,
            %(source_name)s,
            %(source_url)s
        )
        ON CONFLICT (entity_id, context_type)
        DO UPDATE SET
            review_status = EXCLUDED.review_status,
            rationale = EXCLUDED.rationale,
            source_name = EXCLUDED.source_name,
            source_url = EXCLUDED.source_url,
            updated_at = CURRENT_TIMESTAMP
        WHERE NOT (
            EXCLUDED.review_status = 'pending'
            AND historical_context_registry.review_status
                IN ('approved', 'rejected')
        )
    """, resolved)

    persisted = cur.rowcount

    return {
        "manifest_entries": len(entries),
        "persisted_entries": persisted,
        "preserved_review_decisions": (
            len(entries) - persisted
        ),
    }


def run_import(path=DEFAULT_MANIFEST, apply=False):
    """Import historical contexts with dry-run protection."""

    entries = load_context_manifest(path)

    print("HISTORICAL CONTEXT REGISTRY IMPORT")
    print("=" * 70)

    print("Mode:", "APPLY" if apply else "DRY RUN")
    print("Manifest:", path)
    print("Manifest entries:", len(entries))

    with get_connection() as conn:

        try:

            with conn.cursor() as cur:

                result = persist_context_registry(
                    cur,
                    entries,
                )

                for name, count in result.items():
                    print(f"{name:<35} {count:>8,}")

                cur.execute("""
                    SELECT review_status, COUNT(*)
                    FROM historical_context_registry
                    GROUP BY review_status
                    ORDER BY review_status
                """)

                print("\nREGISTRY REVIEW DISTRIBUTION")

                for status, count in cur:
                    print(f"{status:<35} {count:>8,}")

            if apply:
                conn.commit()
                print("\nDATABASE TRANSACTION COMMITTED")

            else:
                conn.rollback()
                print("\nDRY RUN: Transaction rolled back")

        except Exception:
            conn.rollback()
            raise

    return result


def main():

    parser = argparse.ArgumentParser(
        description="Import historical context classifications."
    )

    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit registry classifications.",
    )

    args = parser.parse_args()

    run_import(
        path=args.manifest,
        apply=args.apply,
    )


if __name__ == "__main__":
    main()