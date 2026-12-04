"""Import instrument identities from a MusicBrainz bulk snapshot."""

import argparse
from collections import Counter
from pathlib import Path
from uuid import UUID

from database.connection import get_connection

from data_pipeline.album_metadata.import_bulk_metadata import (
    decode,
)

from data_pipeline.album_metadata.instrument_ontology import (
    extract_instrument,
)


ROOT = Path.home() / "MusicBrainzBulk"

INSTRUMENT_TYPES = {
    "1": "Wind instrument",
    "2": "String instrument",
    "3": "Percussion instrument",
    "4": "Electronic instrument",
    "5": "Other instrument",
    "6": "Ensemble",
    "7": "Family",
}


def normalize_instrument_row(row):
    """Normalize an instrument from MusicBrainz schema 31."""
    if len(row) != 8:
        raise ValueError("Unexpected instrument column count")

    mbid = str(UUID(row[1]))
    name = decode(row[2])
    type_id = decode(row[3])
    description = decode(row[7])

    if not name or not name.strip():
        raise ValueError("Missing instrument name")

    if type_id and type_id not in INSTRUMENT_TYPES:
        raise ValueError(
            f"Unsupported instrument type: {type_id}"
        )

    return extract_instrument({
        "id": mbid,
        "name": name.strip(),
        "type": INSTRUMENT_TYPES.get(type_id),
        "description": (
            description.strip()
            if description and description.strip()
            else None
        ),
    })


def load_instruments(root):
    """Load and validate instruments from a bulk snapshot."""
    schema = (root / "SCHEMA_SEQUENCE").read_text().strip()

    if schema != "31":
        raise RuntimeError(
            f"Unsupported MusicBrainz schema: {schema}"
        )

    instruments = {}

    with (root / "mbdump" / "instrument").open(
        encoding="utf-8"
    ) as file:
        for line in file:
            row = line.rstrip("\n").split("\t")

            instrument = normalize_instrument_row(row)
            mbid = instrument["musicbrainz_id"]

            if mbid in instruments:
                raise ValueError(
                    f"Duplicate instrument identity: {mbid}"
                )

            instruments[mbid] = instrument

    if not instruments:
        raise RuntimeError("Empty instrument source")

    return instruments

def load_existing_instruments(conn):
    """Retrieve existing instrument identities and metadata."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT musicbrainz_id,
                   name,
                   instrument_type,
                   description
            FROM instruments
        """)

        return {
            str(mbid): {
                "musicbrainz_id": str(mbid),
                "name": name,
                "instrument_type": instrument_type,
                "description": description,
            }
            for mbid, name, instrument_type, description
            in cur.fetchall()
        }


def is_missing(value):
    """Determine whether a metadata field is missing."""
    return value is None or not value.strip()


def prepare_import(source, existing):
    """Prepare non-destructive instrument inserts and updates."""
    inserts = []
    updates = []
    totals = Counter()

    for mbid, instrument in source.items():
        totals["inspected"] += 1

        current = existing.get(mbid)

        if current is None:
            inserts.append(instrument.copy())
            totals["new_instruments"] += 1
            continue

        totals["existing_instruments"] += 1

        if current["name"] != instrument["name"]:
            totals["name_differences"] += 1

        changes = {}

        for field in ("instrument_type", "description"):
            old = current[field]
            new = instrument[field]

            if is_missing(old) and not is_missing(new):
                changes[field] = new
                totals[f"recoverable_{field}"] += 1

            elif (
                not is_missing(old)
                and not is_missing(new)
                and old != new
            ):
                totals[f"preserved_{field}_differences"] += 1

        if changes:
            updates.append({
                "musicbrainz_id": mbid,
                **changes,
            })

            totals["instruments_to_update"] += 1

        else:
            totals["unchanged"] += 1

    totals["existing_missing_from_source"] = len(
        set(existing) - set(source)
    )

    return inserts, updates, totals

def apply_import(conn, inserts, updates):
    """Apply instrument inserts and enrichment atomically."""
    totals = Counter()

    with conn.transaction():
        with conn.cursor() as cur:
            for instrument in inserts:
                cur.execute("""
                    INSERT INTO instruments (
                        musicbrainz_id,
                        name,
                        instrument_type,
                        description
                    )
                    VALUES (
                        %(musicbrainz_id)s,
                        %(name)s,
                        %(instrument_type)s,
                        %(description)s
                    )
                    ON CONFLICT (musicbrainz_id)
                    DO NOTHING
                """, instrument)

                if cur.rowcount != 1:
                    raise RuntimeError(
                        "Unexpected instrument insertion count"
                    )

                totals["inserted"] += 1

            for instrument in updates:
                cur.execute("""
                    UPDATE instruments
                    SET instrument_type = CASE
                        WHEN instrument_type IS NULL
                            OR TRIM(instrument_type) = ''
                        THEN COALESCE(%s, instrument_type)
                        ELSE instrument_type
                    END,
                    description = CASE
                        WHEN description IS NULL
                            OR TRIM(description) = ''
                        THEN COALESCE(%s, description)
                        ELSE description
                    END,
                    updated_at = CURRENT_TIMESTAMP
                    WHERE musicbrainz_id = %s
                """, (
                    instrument.get("instrument_type"),
                    instrument.get("description"),
                    instrument["musicbrainz_id"],
                ))

                if cur.rowcount != 1:
                    raise RuntimeError(
                        "Unexpected instrument update count"
                    )

                totals["updated"] += 1

    return totals


def run(apply=False):
    """Preview or apply the bulk instrument import."""
    print("Mode:", "APPLY" if apply else "DRY RUN")

    source = load_instruments(ROOT)

    with get_connection() as conn:
        existing = load_existing_instruments(conn)

        inserts, updates, totals = prepare_import(
            source, existing
        )

        print("\nBULK INSTRUMENT IMPORT")
        print("=" * 65)

        for key, value in sorted(totals.items()):
            print(f"{key:40s} {value:,}")

        print("\nSOURCE METADATA COVERAGE")
        print("=" * 65)

        for field in ("instrument_type", "description"):
            covered = sum(
                not is_missing(item[field])
                for item in source.values()
            )

            print(
                f"{field:25s} "
                f"{covered:,}/{len(source):,} "
                f"({100*covered/len(source):.2f}%)"
            )

        if totals["existing_missing_from_source"]:
            raise RuntimeError(
                "Existing instruments missing from source"
            )

        totals["inserted"] = 0
        totals["updated"] = 0

        if apply:
            results = apply_import(conn, inserts, updates)
            conn.commit()
            totals.update(results)

        print(f"\nInserted: {totals['inserted']:,}")
        print(f"Updated:  {totals['updated']:,}")

        print(
            "DATABASE MODIFICATIONS:",
            totals["inserted"] + totals["updated"],
        )

        print("EXTERNAL API REQUESTS: 0")

    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply import; defaults to dry run.",
    )

    args = parser.parse_args()
    run(apply=args.apply)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())