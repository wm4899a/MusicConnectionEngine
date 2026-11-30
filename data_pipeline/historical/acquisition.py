from psycopg.types.json import Jsonb

from data_pipeline.clients.wikidata_client import (
    get_entities_batch,
)


def load_pending_entities(cur, limit=50, retry_failed=False):
    """Load the next batch of unresolved historical entities."""

    if not 1 <= limit <= 50:
        raise ValueError("Batch size must be between 1 and 50.")

    status = "failed" if retry_failed else "pending"

    cur.execute("""
        SELECT
            e.entity_id,
            e.wikidata_id
        FROM historical_entity_acquisition a
        JOIN historical_entities e
            ON a.entity_id = e.entity_id
        WHERE a.status = %s
        ORDER BY
            (e.label IS NULL) DESC,
            e.entity_id
        LIMIT %s
    """, (status, limit))

    return cur.fetchall()


def select_localized_text(values):
    """Select a display value while retaining raw multilingual data."""

    for language in ("en", "mul", "fr"):

        value = values.get(language, {}).get("value")

        if value and value.strip():
            return value

    for language in sorted(values):

        value = values[language].get("value")

        if value and value.strip():
            return value

    return None


def classify_entity_response(qid, entity):
    """Distinguish successful, missing and redirected identities."""

    if not entity:
        return "failed", None

    if "missing" in entity:
        return "missing", None

    returned_qid = entity.get("id")

    if not returned_qid:
        return "failed", None

    if returned_qid != qid:
        return "redirected", returned_qid

    if not isinstance(entity.get("claims"), dict):
        return "failed", None

    return "success", None


def update_acquisition_status(
    cur,
    entity_id,
    status,
    redirected_qid=None,
    error=None,
):
    """Record the result of an acquisition attempt."""

    cur.execute("""
        UPDATE historical_entity_acquisition
        SET
            status = %s,
            attempt_count = attempt_count + 1,
            redirected_wikidata_id = %s,
            last_error = %s,
            last_attempt_at = CURRENT_TIMESTAMP,
            completed_at = CASE
                WHEN %s IN (
                    'success',
                    'missing',
                    'redirected'
                )
                THEN CURRENT_TIMESTAMP
                ELSE NULL
            END
        WHERE entity_id = %s
    """, (
        status,
        redirected_qid,
        error,
        status,
        entity_id,
    ))


def persist_acquired_entity(cur, entity_id, qid, entity):
    """Preserve raw metadata and resolve display information."""

    label = select_localized_text(
        entity.get("labels", {})
    )

    description = select_localized_text(
        entity.get("descriptions", {})
    )

    cur.execute("""
        INSERT INTO historical_entity_source_records (
            entity_id,
            source_name,
            external_id,
            raw_data
        )
        VALUES (%s, 'Wikidata', %s, %s)
        ON CONFLICT (
            entity_id,
            source_name,
            external_id
        )
        DO UPDATE SET
            raw_data = EXCLUDED.raw_data,
            retrieved_at = CURRENT_TIMESTAMP
    """, (
        entity_id,
        qid,
        Jsonb(entity),
    ))

    cur.execute("""
        UPDATE historical_entities
        SET
            label = COALESCE(label, %s),
            description = COALESCE(description, %s),
            updated_at = CURRENT_TIMESTAMP
        WHERE entity_id = %s
    """, (
        label,
        description,
        entity_id,
    ))


def acquire_entity_batch(cur, batch):
    """Acquire and persist one batch of historical entities."""

    results = {
        "requested": len(batch),
        "success": 0,
        "missing": 0,
        "redirected": 0,
        "failed": 0,
    }

    if not batch:
        return results

    qids = [qid for _, qid in batch]

    try:
        response = get_entities_batch(qids)

    except Exception as exc:

        for entity_id, qid in batch:

            update_acquisition_status(
                cur,
                entity_id,
                "failed",
                error=str(exc),
            )

            results["failed"] += 1

        return results

    entities = response["entities"]

    for entity_id, qid in batch:

        entity = entities.get(qid)

        status, redirected_qid = classify_entity_response(
            qid,
            entity,
        )

        if status == "success":

            persist_acquired_entity(
                cur,
                entity_id,
                qid,
                entity,
            )

        update_acquisition_status(
            cur,
            entity_id,
            status,
            redirected_qid=redirected_qid,
            error=(
                "Incomplete entity response"
                if status == "failed"
                else None
            ),
        )

        results[status] += 1

    return results