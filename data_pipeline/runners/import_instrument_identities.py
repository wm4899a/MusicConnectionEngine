"""Import instrument aliases and identity redirects."""

import argparse
from collections import Counter
from pathlib import Path
from uuid import UUID

from database.connection import get_connection

from data_pipeline.musicbrainz.aliases import (
    normalize_alias,
    parse_timestamp,
)


BULK_ROOT = Path.home() / "MusicBrainzBulk"

SOURCE_NAME = "MusicBrainz"

ALIAS_TYPES = {
    "1": "instrument_name",
    "2": "search_hint",
    "3": "brand_name",
}


def read_rows(root, table):
    """Read a MusicBrainz bulk source table."""
    with (root / "mbdump" / table).open(
        encoding="utf-8"
    ) as file:
        for line in file:
            yield line.rstrip("\n").split("\t")


def load_source_identities(root):
    """Load and validate instrument aliases and redirects."""
    schema = (
        root / "SCHEMA_SEQUENCE"
    ).read_text().strip()

    if schema != "31":
        raise RuntimeError(
            f"Unsupported MusicBrainz schema: {schema}"
        )

    instruments = {
        int(row[0]): str(UUID(row[1]))
        for row in read_rows(root, "instrument")
    }

    canonical_mbids = set(instruments.values())

    aliases = {}
    redirects = {}
    totals = Counter()

    for row in read_rows(root, "instrument_alias"):
        totals["source_alias_records"] += 1

        alias = normalize_alias(row, ALIAS_TYPES)

        source_entity_id = alias.pop("source_entity_id")

        mbid = instruments.get(source_entity_id)

        if mbid is None:
            raise ValueError(
                f"Unresolved alias instrument: "
                f"{source_entity_id}"
            )

        alias_id = alias["source_alias_id"]

        if alias_id in aliases:
            raise ValueError(
                f"Duplicate source alias ID: {alias_id}"
            )

        alias.update({
            "musicbrainz_id": mbid,
            "source_name": SOURCE_NAME,
            "source_url": (
                f"https://musicbrainz.org/"
                f"instrument/{mbid}/aliases"
            ),
        })

        aliases[alias_id] = alias

    for row in read_rows(
        root, "instrument_gid_redirect"
    ):
        totals["source_redirect_records"] += 1

        if len(row) != 3:
            raise ValueError(
                "Unexpected redirect column count"
            )

        old_mbid = str(UUID(row[0]))
        target_id = int(row[1])

        target_mbid = instruments.get(target_id)

        if target_mbid is None:
            raise ValueError(
                f"Unresolved redirect target: {target_id}"
            )

        if old_mbid in canonical_mbids:
            raise ValueError(
                f"Redirect collides with canonical UUID: "
                f"{old_mbid}"
            )

        if old_mbid in redirects:
            raise ValueError(
                f"Duplicate redirect UUID: {old_mbid}"
            )

        redirects[old_mbid] = {
            "old_musicbrainz_id": old_mbid,
            "musicbrainz_id": target_mbid,
            "source_name": SOURCE_NAME,
            "source_created_at": parse_timestamp(row[2]),
        }

    if not aliases:
        raise RuntimeError("Empty instrument alias source")

    totals["verified_aliases"] = len(aliases)
    totals["verified_redirects"] = len(redirects)

    totals["instruments_with_aliases"] = len({
        row["musicbrainz_id"]
        for row in aliases.values()
    })

    totals["redirect_target_instruments"] = len({
        row["musicbrainz_id"]
        for row in redirects.values()
    })

    totals["explicit_locales"] = len({
        row["locale"]
        for row in aliases.values()
        if row["locale"]
    })

    return aliases, redirects, totals

def load_database_state(conn):
    """Load canonical identities and existing identity records."""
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
            SELECT source_alias_id, instrument_id
            FROM instrument_aliases
            WHERE source_name = %s
        """, (SOURCE_NAME,))

        aliases = dict(cur.fetchall())

        cur.execute("""
            SELECT old_musicbrainz_id, instrument_id
            FROM instrument_gid_redirects
        """)

        redirects = {
            str(mbid): instrument_id
            for mbid, instrument_id in cur.fetchall()
        }

    return instruments, aliases, redirects


def prepare_import(
    aliases,
    redirects,
    instruments,
    existing_aliases,
    existing_redirects,
):
    """Reconcile source identities against PostgreSQL."""
    alias_inserts = []
    redirect_inserts = []
    totals = Counter()

    totals["existing_aliases"] = len(existing_aliases)
    totals["existing_redirects"] = len(existing_redirects)

    for alias_id, alias in aliases.items():
        mbid = alias["musicbrainz_id"]
        instrument_id = instruments.get(mbid)

        if instrument_id is None:
            raise ValueError(
                f"Unresolved database alias instrument: {mbid}"
            )

        if alias_id in existing_aliases:
            if existing_aliases[alias_id] != instrument_id:
                raise ValueError(
                    f"Existing alias identity conflict: {alias_id}"
                )

            totals["aliases_already_imported"] += 1
            continue

        row = alias.copy()
        row.pop("musicbrainz_id")
        row["instrument_id"] = instrument_id

        alias_inserts.append(row)

    for old_mbid, redirect in redirects.items():
        target_mbid = redirect["musicbrainz_id"]
        instrument_id = instruments.get(target_mbid)

        if instrument_id is None:
            raise ValueError(
                f"Unresolved database redirect target: "
                f"{target_mbid}"
            )

        if old_mbid in instruments:
            raise ValueError(
                f"Redirect collides with database identity: "
                f"{old_mbid}"
            )

        if old_mbid in existing_redirects:
            if existing_redirects[old_mbid] != instrument_id:
                raise ValueError(
                    f"Existing redirect conflict: {old_mbid}"
                )

            totals["redirects_already_imported"] += 1
            continue

        row = redirect.copy()
        row.pop("musicbrainz_id")
        row["instrument_id"] = instrument_id

        redirect_inserts.append(row)

    totals["new_aliases"] = len(alias_inserts)
    totals["new_redirects"] = len(redirect_inserts)

    totals["projected_aliases"] = (
        len(existing_aliases) + len(alias_inserts)
    )

    totals["projected_redirects"] = (
        len(existing_redirects) + len(redirect_inserts)
    )

    totals["existing_aliases_not_reproduced"] = len(
        set(existing_aliases) - set(aliases)
    )

    totals["existing_redirects_not_reproduced"] = len(
        set(existing_redirects) - set(redirects)
    )

    return alias_inserts, redirect_inserts, totals

def apply_import(conn, alias_inserts, redirect_inserts):
    """Insert aliases and redirects within one transaction."""
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO instrument_aliases (
                instrument_id,
                name,
                sort_name,
                normalized_name,
                locale,
                alias_type,
                primary_for_locale,
                ended,
                begin_date_year,
                begin_date_month,
                begin_date_day,
                end_date_year,
                end_date_month,
                end_date_day,
                source_name,
                source_alias_id,
                source_url,
                source_last_updated
            )
            VALUES (
                %(instrument_id)s,
                %(name)s,
                %(sort_name)s,
                %(normalized_name)s,
                %(locale)s,
                %(alias_type)s,
                %(primary_for_locale)s,
                %(ended)s,
                %(begin_date_year)s,
                %(begin_date_month)s,
                %(begin_date_day)s,
                %(end_date_year)s,
                %(end_date_month)s,
                %(end_date_day)s,
                %(source_name)s,
                %(source_alias_id)s,
                %(source_url)s,
                %(source_last_updated)s
            )
            ON CONFLICT (
                source_name,
                source_alias_id
            ) DO NOTHING
        """, alias_inserts)

        inserted_aliases = cur.rowcount

        cur.executemany("""
            INSERT INTO instrument_gid_redirects (
                old_musicbrainz_id,
                instrument_id,
                source_name,
                source_created_at
            )
            VALUES (
                %(old_musicbrainz_id)s,
                %(instrument_id)s,
                %(source_name)s,
                %(source_created_at)s
            )
            ON CONFLICT (
                old_musicbrainz_id
            ) DO NOTHING
        """, redirect_inserts)

        inserted_redirects = cur.rowcount

    if inserted_aliases != len(alias_inserts):
        raise RuntimeError(
            "Alias insertion count mismatch: "
            f"expected {len(alias_inserts)}, "
            f"inserted {inserted_aliases}"
        )

    if inserted_redirects != len(redirect_inserts):
        raise RuntimeError(
            "Redirect insertion count mismatch: "
            f"expected {len(redirect_inserts)}, "
            f"inserted {inserted_redirects}"
        )

    return inserted_aliases, inserted_redirects

def print_summary(title, totals):
    print(f"\n{title}")
    print("=" * 65)

    for key, value in sorted(totals.items()):
        print(f"{key:42s} {value:,}")


def run(apply=False):
    """Preview or apply instrument identity enrichment."""
    print("Mode:", "APPLY" if apply else "DRY RUN")

    aliases, redirects, source_totals = (
        load_source_identities(BULK_ROOT)
    )

    print_summary(
        "SOURCE VALIDATION",
        source_totals,
    )

    inserted_aliases = 0
    inserted_redirects = 0

    with get_connection() as conn:
        instruments, existing_aliases, existing_redirects = (
            load_database_state(conn)
        )

        alias_inserts, redirect_inserts, totals = (
            prepare_import(
                aliases,
                redirects,
                instruments,
                existing_aliases,
                existing_redirects,
            )
        )

        print_summary(
            "IDENTITY RECONCILIATION",
            totals,
        )

        if apply and (alias_inserts or redirect_inserts):
            try:
                inserted_aliases, inserted_redirects = (
                    apply_import(
                        conn,
                        alias_inserts,
                        redirect_inserts,
                    )
                )

                (
                    after_instruments,
                    after_aliases,
                    after_redirects,
                ) = load_database_state(conn)

                expected_aliases = {
                    **existing_aliases,
                    **{
                        row["source_alias_id"]:
                            row["instrument_id"]
                        for row in alias_inserts
                    },
                }

                expected_redirects = {
                    **existing_redirects,
                    **{
                        row["old_musicbrainz_id"]:
                            row["instrument_id"]
                        for row in redirect_inserts
                    },
                }

                if after_instruments != instruments:
                    raise RuntimeError(
                        "Canonical identities changed"
                    )

                if after_aliases != expected_aliases:
                    raise RuntimeError(
                        "Alias reconciliation failed"
                    )

                if after_redirects != expected_redirects:
                    raise RuntimeError(
                        "Redirect reconciliation failed"
                    )

                conn.commit()

            except Exception:
                conn.rollback()
                raise

        else:
            conn.rollback()

    result = {
        "inserted_aliases": inserted_aliases,
        "inserted_redirects": inserted_redirects,
        "database_modifications": (
            inserted_aliases + inserted_redirects
        ),
    }

    print_summary("IMPORT RESULTS", result)

    print("EXTERNAL API REQUESTS: 0")

    return result


def main():
    parser = argparse.ArgumentParser(
        description=__doc__
    )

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