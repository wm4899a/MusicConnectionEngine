from database.connection import get_connection

def extract_artist_description(raw_data, wikidata_id):
    """
    Extract an English artist description from a
    previously stored Wikidata API response.
    """

    entities = raw_data.get("entities", {})
    entity = entities.get(wikidata_id, {})

    if entity.get("missing"):
        return None

    description = (
        entity.get("descriptions", {})
        .get("en", {})
        .get("value")
    )

    if not isinstance(description, str):
        return None

    description = description.strip()

    return description or None

def import_artist_descriptions(limit=10, dry_run=True):
    """
    Populate missing artist descriptions from stored Wikidata records.

    Defaults to a dry run to prevent accidental updates.
    """
    updated = 0
    missing = 0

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
                    ON a.artist_id = sr.artist_id
                WHERE sr.source_name = 'Wikidata'
                  AND sr.external_id = a.wikidata_id
                  AND a.wikidata_id IS NOT NULL
                  AND NULLIF(TRIM(a.description), '') IS NULL
                  AND NULLIF(
                        TRIM(
                            sr.raw_data -> 'entities'
                                        -> a.wikidata_id
                                        -> 'descriptions'
                                        -> 'en'
                                        ->> 'value'
                        ),
                        ''
                    ) IS NOT NULL
                ORDER BY a.artist_id, sr.retrieved_at DESC
                LIMIT %s
            """, (limit,))

            records = cur.fetchall()

            for artist_id, name, wikidata_id, raw_data in records:
                description = extract_artist_description(
                    raw_data, wikidata_id
                )

                if description is None:
                    missing += 1
                    continue

                if dry_run:
                    print(f"[DRY RUN] {name}: {description}")
                else:
                    cur.execute("""
                        UPDATE artists
                        SET description = %s,
                            updated_at = NOW()
                        WHERE artist_id = %s
                          AND NULLIF(TRIM(description), '') IS NULL
                    """, (description, artist_id))

                    updated += cur.rowcount

            if dry_run:
                conn.rollback()
            else:
                conn.commit()

    print(f"\nRecords examined: {len(records)}")
    print(f"Descriptions available: {len(records) - missing}")
    print(f"Descriptions updated: {updated}")
    print(f"Descriptions unavailable: {missing}")

    return updated