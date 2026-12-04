from data_pipeline.artists.artist_facts import (
    extract_artist_facts,
    load_artist_fact_sources,
    load_existing_fact_labels,
    resolve_fact_labels,
)
from database.connection import get_connection

def import_local_artist_facts(limit=10, dry_run=True, after_artist_id=0):
    """
    Import historical facts from stored Wikidata records.

    Defaults to a dry run. Only facts with resolved
    human-readable labels are eligible for insertion.
    """
    records = load_artist_fact_sources(
        limit=limit,
        after_artist_id=after_artist_id,
    )
    labels = load_existing_fact_labels()

    # Collect all Wikidata identifiers needed by this batch.
    entity_ids = set()

    for artist_id, name, wikidata_id, raw_data in records:
        facts = extract_artist_facts(raw_data, wikidata_id)

        for fact in facts:
            entity_ids.add(fact["value_wikidata_id"])

    # Resolve missing labels before inserting any facts.
    if not dry_run and entity_ids:
        labels = resolve_fact_labels(
            sorted(entity_ids),
            cached_labels=labels,
        )

    available = 0
    unresolved = 0
    submitted = 0

    for artist_id, name, wikidata_id, raw_data in records:
        facts = extract_artist_facts(raw_data, wikidata_id)

        for fact in facts:
            entity_id = fact["value_wikidata_id"]
            label = labels.get(entity_id)

            if not label:
                unresolved += 1
                continue

            available += 1

            if dry_run:
                print(
                    f"[DRY RUN] {name}: "
                    f"{fact['property_name']} → {label}"
                )

        if not dry_run:
            submitted += save_artist_facts(
                artist_id=artist_id,
                facts=facts,
                labels=labels,
            )

    print(f"\nArtists examined: {len(records)}")
    print(f"Facts with cached labels: {available}")
    print(f"Facts awaiting labels: {unresolved}")
    print(f"New facts inserted: {submitted}")

    return {
        "artists_processed": len(records),
        "facts_available": available,
        "facts_unresolved": unresolved,
        "facts_inserted": submitted,
        "last_artist_id": records[-1][0] if records else after_artist_id,
    }

def save_artist_facts(artist_id, facts, labels):
    """
    Save resolved artist facts to PostgreSQL.

    Existing relationships are preserved using
    the database's uniqueness constraint.
    """
    rows = []

    for fact in facts:
        entity_id = fact["value_wikidata_id"]
        label = labels.get(entity_id)

        if not isinstance(label, str) or not label.strip():
            continue

        rows.append((
            artist_id,
            fact["property_name"],
            entity_id,
            label,
        ))

    if not rows:
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            inserted = 0

            for row in rows:
                cur.execute("""
                            INSERT INTO artist_wikidata_facts (artist_id,
                                                               property_name,
                                                               value_wikidata_id,
                                                               value_label)
                            VALUES (%s, %s, %s, %s) ON CONFLICT (
                        artist_id,
                        property_name,
                        value_wikidata_id
                    )
                    DO NOTHING
                            """, row)

                inserted += cur.rowcount

        conn.commit()

    return inserted