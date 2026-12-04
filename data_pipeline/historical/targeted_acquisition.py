"""Acquire explicitly selected historical entities."""

import re

from database.connection import get_connection

from data_pipeline.historical.acquisition import (
    acquire_entity_batch,
)


def normalize_qids(qids):
    """Validate and deduplicate explicitly selected identities."""

    normalized = []

    for qid in qids:

        qid = qid.strip().upper()

        if not re.fullmatch(r"Q[1-9][0-9]*", qid):
            raise ValueError(f"Invalid Wikidata identity: {qid}")

        if len(qid) > 32:
            raise ValueError(f"Wikidata identity too long: {qid}")

        if qid not in normalized:
            normalized.append(qid)

    if not 1 <= len(normalized) <= 50:
        raise ValueError("Select between 1 and 50 unique identities.")

    return normalized


def prepare_targeted_batch(cur, qids, retry_failed=False):
    """Register missing identities without resetting existing metadata."""

    qids = normalize_qids(qids)

    cur.executemany("""
        INSERT INTO historical_entities (
            wikidata_id
        )
        VALUES (%s)
        ON CONFLICT (wikidata_id) DO NOTHING
    """, [(qid,) for qid in qids])

    cur.execute("""
        INSERT INTO historical_entity_acquisition (
            entity_id
        )
        SELECT entity_id
        FROM historical_entities
        WHERE wikidata_id = ANY(%s)
        ON CONFLICT (entity_id) DO NOTHING
    """, (qids,))

    statuses = ["pending"]

    if retry_failed:
        statuses.append("failed")

    cur.execute("""
        SELECT
            e.entity_id,
            e.wikidata_id
        FROM historical_entities e
        JOIN historical_entity_acquisition a
            ON a.entity_id = e.entity_id
        WHERE e.wikidata_id = ANY(%s)
          AND a.status = ANY(%s)
        ORDER BY e.wikidata_id
    """, (qids, statuses))

    return cur.fetchall()


def run_targeted_acquisition(
    qids,
    *,
    apply=False,
    retry_failed=False,
):
    """Acquire only requested entities in a controlled transaction."""

    qids = normalize_qids(qids)

    print("TARGETED HISTORICAL ACQUISITION")
    print("=" * 75)
    print("Mode:", "APPLY" if apply else "DRY RUN")
    print("Selected identities:", len(qids))

    with get_connection() as conn:

        assert not conn.autocommit

        try:
            with conn.cursor() as cur:

                batch = prepare_targeted_batch(
                    cur,
                    qids,
                    retry_failed=retry_failed,
                )

                result = acquire_entity_batch(cur, batch)

                print("\nACQUISITION RESULTS")
                print("=" * 75)

                for name, count in result.items():
                    print(f"{name:<30} {count:>8}")

                cur.execute("""
                    SELECT
                        e.wikidata_id,
                        e.label,
                        a.status,
                        a.attempt_count,
                        a.redirected_wikidata_id,
                        a.last_error
                    FROM historical_entities e
                    JOIN historical_entity_acquisition a
                        ON a.entity_id = e.entity_id
                    WHERE e.wikidata_id = ANY(%s)
                    ORDER BY e.wikidata_id
                """, (qids,))

                print("\nTARGETED ENTITY STATUS")
                print("=" * 75)

                for qid, label, status, attempts, redirect, error in cur:

                    print(
                        f"{qid:<15}"
                        f"{str(label):<35}"
                        f"{status:<15}"
                        f"Attempts: {attempts}"
                    )

                    if redirect:
                        print("  Redirect:", redirect)

                    if error:
                        print("  Error:", error)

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
