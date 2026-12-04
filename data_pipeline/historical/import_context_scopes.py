import argparse
import csv
import re
from pathlib import Path

from database.connection import get_connection

from data_pipeline.historical.import_context_registry import (
    CONTEXT_TYPES,
)

from data_pipeline.historical.import_region_memberships import (
    parse_optional_year,
    REVIEW_STATUSES,
)


DEFAULT_MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "historical"
    / "context_scopes.csv"
)

SCOPE_TYPES = frozenset({
    "event_location",
    "affected_region",
    "cultural_center",
    "migration_origin",
    "migration_destination",
})

REQUIRED_FIELDS = frozenset({
    "context_wikidata_id",
    "context_type",
    "geographical_wikidata_id",
    "scope_type",
    "start_year",
    "end_year",
    "review_status",
    "rationale",
    "source_name",
    "source_url",
})


def load_scope_manifest(path=DEFAULT_MANIFEST):
    """Load and validate historical context scopes."""

    entries = []
    seen = set()

    with Path(path).open(
        encoding="utf-8",
        newline="",
    ) as handle:

        reader = csv.DictReader(handle)

        if (
            set(reader.fieldnames or []) != REQUIRED_FIELDS
            or len(reader.fieldnames or []) != len(REQUIRED_FIELDS)
        ):
            raise ValueError("Invalid context scope columns.")

        for line_number, row in enumerate(reader, start=2):

            if None in row or any(
                value is None for value in row.values()
            ):
                raise ValueError(
                    f"Malformed scope row {line_number}."
                )

            entry = {
                key: value.strip()
                for key, value in row.items()
            }

            for field in (
                "context_wikidata_id",
                "geographical_wikidata_id",
            ):

                if not re.fullmatch(
                    r"Q[1-9][0-9]*",
                    entry[field],
                ):
                    raise ValueError(
                        f"Invalid identity on row {line_number}."
                    )

            if (
                entry["context_wikidata_id"]
                == entry["geographical_wikidata_id"]
            ):
                raise ValueError("Self-scopes are prohibited.")

            if entry["context_type"] not in CONTEXT_TYPES:
                raise ValueError("Invalid context type.")

            if entry["scope_type"] not in SCOPE_TYPES:
                raise ValueError("Invalid scope type.")

            if entry["review_status"] not in REVIEW_STATUSES:
                raise ValueError("Invalid review status.")

            for field in (
                "rationale",
                "source_name",
                "source_url",
            ):

                if not entry[field]:
                    raise ValueError(
                        f"Missing {field} on row {line_number}."
                    )

            for field in ("start_year", "end_year"):

                entry[field] = parse_optional_year(
                    entry[field]
                )

            start = entry["start_year"]
            end = entry["end_year"]

            if (
                start is not None
                and end is not None
                and start > end
            ):
                raise ValueError("Reversed scope boundaries.")

            identity = (
                entry["context_wikidata_id"],
                entry["context_type"],
                entry["geographical_wikidata_id"],
                entry["scope_type"],
                start,
                end,
            )

            if identity in seen:
                raise ValueError("Duplicate historical scope.")

            seen.add(identity)
            entries.append(entry)

    return entries


def resolve_scope_entities(cur, entries):
    """Resolve historical and geographical entity identities."""

    qids = sorted({
        entry[field]
        for entry in entries
        for field in (
            "context_wikidata_id",
            "geographical_wikidata_id",
        )
    })

    if not qids:
        return {}

    cur.execute("""
        SELECT wikidata_id, entity_id
        FROM historical_entities
        WHERE wikidata_id = ANY(%s)
    """, (qids,))

    identities = dict(cur.fetchall())

    missing = set(qids) - set(identities)

    if missing:
        raise ValueError(
            "Unresolved scope identities: "
            + ", ".join(sorted(missing))
        )

    return identities


def validate_context_registrations(
    cur,
    entries,
    identities,
):
    """Ensure every context has a matching registry entry."""

    required = {
        (
            identities[entry["context_wikidata_id"]],
            entry["context_type"],
        )
        for entry in entries
    }

    if not required:
        return

    context_ids = sorted({
        entity_id
        for entity_id, context_type in required
    })

    cur.execute("""
        SELECT entity_id, context_type
        FROM historical_context_registry
        WHERE entity_id = ANY(%s)
    """, (context_ids,))

    registered = set(cur.fetchall())

    missing = required - registered

    if missing:
        raise ValueError(
            f"Unregistered historical contexts: {sorted(missing)}"
        )


def persist_context_scopes(cur, entries):
    """Persist context scopes while preserving review decisions."""

    identities = resolve_scope_entities(cur, entries)

    validate_context_registrations(
        cur,
        entries,
        identities,
    )

    values = [
        (
            identities[entry["context_wikidata_id"]],
            entry["context_type"],
            identities[entry["geographical_wikidata_id"]],
            entry["scope_type"],
            entry["start_year"],
            entry["end_year"],
            entry["review_status"],
            entry["rationale"],
            entry["source_name"],
            entry["source_url"],
        )
        for entry in entries
    ]

    if not values:
        return {
            "manifest_entries": 0,
            "persisted_entries": 0,
            "preserved_review_decisions": 0,
        }

    cur.executemany("""
        INSERT INTO historical_context_scopes (
            context_entity_id,
            context_type,
            geographical_entity_id,
            scope_type,
            start_year,
            end_year,
            review_status,
            rationale,
            source_name,
            source_url
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s
        )
        ON CONFLICT (
            context_entity_id,
            context_type,
            geographical_entity_id,
            scope_type,
            COALESCE(start_year, 0),
            COALESCE(end_year, 0)
        )
        DO UPDATE SET
            review_status = EXCLUDED.review_status,
            rationale = EXCLUDED.rationale,
            source_name = EXCLUDED.source_name,
            source_url = EXCLUDED.source_url,
            updated_at = NOW()

        WHERE NOT (
            historical_context_scopes.review_status
                IN ('approved', 'rejected')
            AND EXCLUDED.review_status = 'pending'
        )
    """, values)

    persisted = cur.rowcount

    return {
        "manifest_entries": len(entries),
        "persisted_entries": persisted,
        "preserved_review_decisions": (
            len(entries) - persisted
        ),
    }


def run_import(path=DEFAULT_MANIFEST, apply=False):
    """Import historical context scopes."""

    entries = load_scope_manifest(path)

    print("HISTORICAL CONTEXT SCOPE IMPORT")
    print("=" * 75)
    print("Mode:", "APPLY" if apply else "DRY RUN")

    with get_connection() as conn:

        try:

            with conn.cursor() as cur:

                results = persist_context_scopes(
                    cur,
                    entries,
                )

                for key, value in results.items():
                    print(f"{key:<35} {value:>8,}")

                cur.execute("""
                    SELECT
                        scope_type,
                        review_status,
                        COUNT(*)
                    FROM historical_context_scopes
                    GROUP BY scope_type, review_status
                    ORDER BY scope_type, review_status
                """)

                print("\nSCOPE DISTRIBUTION")

                for kind, status, count in cur:

                    print(
                        f"{kind:<25}"
                        f"{status:<15}"
                        f"{count:>8,}"
                    )

            if apply:

                conn.commit()

                print("\nDATABASE TRANSACTION COMMITTED")

            else:

                conn.rollback()

                print("\nDRY RUN: Transaction rolled back")

        except Exception:

            conn.rollback()
            raise

    return results


def main():

    parser = argparse.ArgumentParser(
        description="Import historical context scopes."
    )

    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    run_import(
        path=args.manifest,
        apply=args.apply,
    )


if __name__ == "__main__":
    main()