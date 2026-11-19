import requests
from data_pipeline.clients.wikidata_client import (
    HISTORICAL_PROPERTIES,
    extract_entity_ids,
    get_entity_labels,
)
from database.connection import get_connection
import time

def extract_artist_facts(raw_data, wikidata_id):
    """
    Extract historical and musical relationships
    from a stored Wikidata response.

    Returns property names paired with Wikidata entity IDs.
    """
    entity = raw_data.get("entities", {}).get(wikidata_id)

    if not entity or entity.get("missing"):
        return []

    facts = []

    for property_name, property_id in HISTORICAL_PROPERTIES.items():
        entity_ids = extract_entity_ids(entity, property_id)

        for entity_id in entity_ids:
            facts.append({
                "property_name": property_name,
                "value_wikidata_id": entity_id,
            })

    return facts

def load_artist_fact_sources(limit=10, after_artist_id=0):
    """
    Load verified artist Wikidata source records
    for historical-fact extraction.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT DISTINCT ON (a.artist_id)
                    a.artist_id,
                    a.name,
                    a.wikidata_id,
                    sr.raw_data
                FROM artists a
                JOIN artist_source_records sr
                    ON sr.artist_id = a.artist_id
                WHERE sr.source_name = 'Wikidata'
                  AND sr.external_id = a.wikidata_id
                  AND a.wikidata_id IS NOT NULL
                  AND a.artist_id > %s
                ORDER BY a.artist_id, sr.retrieved_at DESC
                LIMIT %s
            """, (after_artist_id, limit))

            return cur.fetchall()

def load_existing_fact_labels():
    """
    Retrieve previously resolved Wikidata labels
    from the historical facts table.
    """
    labels = {}

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                        SELECT wikidata_id, label
                        FROM wikidata_entity_labels
                        WHERE language = 'en'
                        ORDER BY wikidata_id
                        """)

            for wikidata_id, label in cur.fetchall():
                labels[wikidata_id] = label

    return labels

def save_fact_labels(labels):
    """
    Save resolved Wikidata labels to the persistent cache.
    Existing labels are preserved.
    """
    if not labels:
        return 0

    rows = [
        (wikidata_id, "en", label)
        for wikidata_id, label in labels.items()
        if isinstance(label, str)
        and label.strip()
        and label != "Unknown"
    ]

    if not rows:
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany("""
                INSERT INTO wikidata_entity_labels (
                    wikidata_id, language, label
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (wikidata_id, language)
                DO NOTHING
            """, rows)

        conn.commit()

    return len(rows)

def resolve_fact_labels(entity_ids, cached_labels=None):
    """
    Resolve Wikidata IDs using cached labels first,
    then retrieve missing labels in batches.
    """
    labels = dict(cached_labels or {})

    missing_ids = [
        entity_id
        for entity_id in dict.fromkeys(entity_ids)
        if entity_id not in labels
    ]

    for index in range(0, len(missing_ids), 50):
        batch = missing_ids[index:index + 50]

        for attempt in range(4):
            try:
                fetched = get_entity_labels(batch)
                break
            except requests.RequestException:
                if attempt == 3:
                    raise

                delay = 2 ** attempt
                print(
                    f"Wikidata request failed. "
                    f"Retrying in {delay} seconds..."
                )
                time.sleep(delay)
        new_labels = {}

        for entity_id, label in fetched.items():
            if (
                    entity_id in batch
                    and isinstance(label, str)
                    and label.strip()
                    and label != "Unknown"
            ):
                new_labels[entity_id] = label
                labels[entity_id] = label

        if new_labels:
            save_fact_labels(new_labels)

        # Avoid unnecessary delay after the final batch.
        if index + 50 < len(missing_ids):
            time.sleep(0.5)

    return labels