"""Recover instrument associations from stored musical credits."""

import argparse

from database.connection import get_connection


CANDIDATE_QUERY = """
    SELECT DISTINCT
        mc.credit_id,
        i.instrument_id
    FROM music_credits AS mc
    CROSS JOIN LATERAL jsonb_each_text(
        CASE
            WHEN jsonb_typeof(mc.attributes->'ids') = 'object'
            THEN mc.attributes->'ids'
            ELSE '{}'::jsonb
        END
    ) AS attribute(name, mbid)
    JOIN instruments AS i
        ON i.musicbrainz_id::text = attribute.mbid
    WHERE mc.role = 'instrument'
"""


def audit_associations(conn):
    """Measure existing and recoverable instrument associations."""
    with conn.cursor() as cur:
        cur.execute(f"""
            WITH candidates AS (
                {CANDIDATE_QUERY}
            ),
            missing AS (
                SELECT credit_id, instrument_id
                FROM candidates

                EXCEPT

                SELECT credit_id, instrument_id
                FROM music_credit_instruments
            ),
            unreproduced AS (
                SELECT credit_id, instrument_id
                FROM music_credit_instruments

                EXCEPT

                SELECT credit_id, instrument_id
                FROM candidates
            )
            SELECT
                (SELECT COUNT(*)
                 FROM music_credit_instruments),

                (SELECT COUNT(*)
                 FROM candidates),

                (SELECT COUNT(*)
                 FROM missing),

                (SELECT COUNT(*)
                 FROM unreproduced),

                (SELECT COUNT(DISTINCT instrument_id)
                 FROM music_credit_instruments),

                (SELECT COUNT(DISTINCT instrument_id)
                 FROM candidates)
        """)

        row = cur.fetchone()

    return dict(zip(
        (
            "existing_associations",
            "candidate_associations",
            "recoverable_associations",
            "unreproduced_associations",
            "existing_instruments",
            "candidate_instruments",
        ),
        row,
    ))

def apply_backfill(conn, expected):
    """Insert missing associations atomically."""
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"""
                WITH candidates AS (
                    {CANDIDATE_QUERY}
                )
                INSERT INTO music_credit_instruments (
                    credit_id,
                    instrument_id
                )
                SELECT credit_id, instrument_id
                FROM candidates
                ON CONFLICT (
                    credit_id,
                    instrument_id
                )
                DO NOTHING
            """)

            inserted = cur.rowcount

            if inserted != expected:
                raise RuntimeError(
                    f"Expected {expected:,} insertions, "
                    f"received {inserted:,}"
                )

        verified = audit_associations(conn)

        if verified["recoverable_associations"] != 0:
            raise RuntimeError(
                "Recoverable associations remain after insertion"
            )

        if verified["unreproduced_associations"] != 0:
            raise RuntimeError(
                "Existing associations could not be reproduced"
            )

    return inserted


def run(apply=False):
    """Preview or apply the instrument association backfill."""
    print("Mode:", "APPLY" if apply else "DRY RUN")

    with get_connection() as conn:
        results = audit_associations(conn)

        print("\nCREDIT-INSTRUMENT BACKFILL")
        print("=" * 65)

        for key, value in results.items():
            print(f"{key:40s} {value:,}")

        if results["unreproduced_associations"]:
            raise RuntimeError(
                "Existing association reconciliation failed"
            )

        inserted = 0

        if apply and results["recoverable_associations"]:
            inserted = apply_backfill(
                conn,
                results["recoverable_associations"],
            )

            conn.commit()

        print(f"\nInserted associations: {inserted:,}")
        print("DATABASE MODIFICATIONS:", inserted)
        print("EXTERNAL API REQUESTS: 0")

    return {
        **results,
        "inserted": inserted,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply backfill; defaults to dry run.",
    )

    args = parser.parse_args()
    run(apply=args.apply)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())