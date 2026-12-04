import argparse
import csv
import re
from pathlib import Path

from database.connection import get_connection


DEFAULT_MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "historical"
    / "region_memberships.csv"
)

MEMBERSHIP_TYPES = frozenset({
    "cultural_region",
    "historical_region",
    "geographical_region",
    "musical_region",
})

REVIEW_STATUSES = frozenset({
    "pending",
    "approved",
    "rejected",
})

REQUIRED_FIELDS = frozenset({
    "member_wikidata_id",
    "region_wikidata_id",
    "membership_type",
    "start_year",
    "end_year",
    "review_status",
    "rationale",
    "source_name",
    "source_url",
})


def parse_optional_year(value):
    """Validate an optional historical year."""

    if not value:
        return None

    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError(f"Invalid year: {value}")

    year = int(value)

    if not 0 < year <= 2147483647:
        raise ValueError(f"Invalid year: {value}")

    return year


def load_region_manifest(path=DEFAULT_MANIFEST):
    """Load and validate regional membership definitions."""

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
            raise ValueError("Invalid regional manifest columns.")

        for line_number, row in enumerate(reader, start=2):

            if None in row or any(
                value is None for value in row.values()
            ):
                raise ValueError(
                    f"Malformed manifest row {line_number}."
                )

            entry = {
                key: value.strip()
                for key, value in row.items()
            }

            for field in (
                "member_wikidata_id",
                "region_wikidata_id",
            ):

                if not re.fullmatch(
                    r"Q[1-9][0-9]*",
                    entry[field],
                ):
                    raise ValueError(
                        f"Invalid identity on row {line_number}."
                    )

            if (
                entry["member_wikidata_id"]
                == entry["region_wikidata_id"]
            ):
                raise ValueError("Self-membership is prohibited.")

            if entry["membership_type"] not in MEMBERSHIP_TYPES:
                raise ValueError("Invalid membership type.")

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

            entry["start_year"] = parse_optional_year(
                entry["start_year"]
            )

            entry["end_year"] = parse_optional_year(
                entry["end_year"]
            )

            start = entry["start_year"]
            end = entry["end_year"]

            if (
                start is not None
                and end is not None
                and start > end
            ):
                raise ValueError("Reversed membership boundaries.")

            identity = (
                entry["member_wikidata_id"],
                entry["region_wikidata_id"],
                entry["membership_type"],
                start,
                end,
            )

            if identity in seen:
                raise ValueError("Duplicate regional membership.")

            seen.add(identity)
            entries.append(entry)

    return entries


def resolve_region_entities(cur, entries):
    """Resolve manifest identities to database entity IDs."""

    qids = sorted({
        entry[field]
        for entry in entries
        for field in (
            "member_wikidata_id",
            "region_wikidata_id",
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
            "Unresolved geographical entities: "
            + ", ".join(sorted(missing))
        )

    return identities


def persist_region_memberships(cur, entries):
    """Persist regional memberships while preserving reviews."""

    identities = resolve_region_entities(cur, entries)

    values = [
        (
            identities[entry["member_wikidata_id"]],
            identities[entry["region_wikidata_id"]],
            entry["membership_type"],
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
        INSERT INTO geographical_region_memberships (
            member_entity_id,
            region_entity_id,
            membership_type,
            start_year,
            end_year,
            review_status,
            rationale,
            source_name,
            source_url
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s
        )
        ON CONFLICT (
            member_entity_id,
            region_entity_id,
            membership_type,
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
            geographical_region_memberships.review_status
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
    """Import reviewed regional membership definitions."""

    entries = load_region_manifest(path)

    print("REGIONAL MEMBERSHIP IMPORT")
    print("=" * 75)
    print("Mode:", "APPLY" if apply else "DRY RUN")

    with get_connection() as conn:

        try:

            with conn.cursor() as cur:

                results = persist_region_memberships(
                    cur,
                    entries,
                )

                for key, value in results.items():
                    print(f"{key:<35} {value:>8,}")

                cur.execute("""
                    SELECT
                        membership_type,
                        review_status,
                        COUNT(*)
                    FROM geographical_region_memberships
                    GROUP BY membership_type, review_status
                    ORDER BY membership_type, review_status
                """)

                print("\nMEMBERSHIP DISTRIBUTION")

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

                print("\nDRY RUN: Database changes rolled back")

        except Exception:

            conn.rollback()
            raise

    return results


def main():

    parser = argparse.ArgumentParser(
        description="Import geographical region memberships."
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