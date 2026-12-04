from psycopg.types.json import Jsonb


def upsert_historical_entities(cur, entities):
    """Bulk upsert historical entities and resolve internal IDs."""

    if not entities:
        return {}

    cur.executemany("""
        INSERT INTO historical_entities (
            wikidata_id,
            label,
            description,
            entity_type
        )
        VALUES (
            %(wikidata_id)s,
            %(label)s,
            %(description)s,
            %(entity_type)s
        )
        ON CONFLICT (wikidata_id)
        DO UPDATE SET
            label = COALESCE(
                EXCLUDED.label,
                historical_entities.label
            ),
            description = COALESCE(
                EXCLUDED.description,
                historical_entities.description
            ),
            entity_type = COALESCE(
                EXCLUDED.entity_type,
                historical_entities.entity_type
            ),
            updated_at = CURRENT_TIMESTAMP
    """, entities)

    qids = [
        entity["wikidata_id"]
        for entity in entities
    ]

    cur.execute("""
        SELECT wikidata_id, entity_id
        FROM historical_entities
        WHERE wikidata_id = ANY(%s)
    """, (qids,))

    return dict(cur.fetchall())

def upsert_historical_statements(
    cur,
    statements,
    entity_ids,
):
    """Bulk persist explicit artist-to-entity statements."""

    if not statements:
        return 0

    rows = [
        {
            **statement,
            "entity_id": entity_ids[
                statement["target_wikidata_id"]
            ],
            "qualifiers": Jsonb(
                statement["qualifiers"]
            ),
            "source_references": Jsonb(
                statement["source_references"]
            ),
        }
        for statement in statements
    ]

    cur.executemany("""
        INSERT INTO historical_statements (
            artist_id,
            entity_id,
            wikidata_statement_id,
            property_id,
            property_name,
            statement_rank,
            qualifiers,
            source_references,
            source_name,
            source_url
        )
        VALUES (
            %(artist_id)s,
            %(entity_id)s,
            %(wikidata_statement_id)s,
            %(property_id)s,
            %(property_name)s,
            %(statement_rank)s,
            %(qualifiers)s,
            %(source_references)s,
            %(source_name)s,
            %(source_url)s
        )
        ON CONFLICT (wikidata_statement_id)
        DO UPDATE SET
            entity_id = EXCLUDED.entity_id,
            property_id = EXCLUDED.property_id,
            property_name = EXCLUDED.property_name,
            statement_rank = EXCLUDED.statement_rank,
            qualifiers = EXCLUDED.qualifiers,
            source_references = EXCLUDED.source_references,
            source_url = EXCLUDED.source_url,
            updated_at = CURRENT_TIMESTAMP
        WHERE historical_statements.artist_id =
            EXCLUDED.artist_id
    """, rows)

    if cur.rowcount != len(rows):
        raise ValueError("Historical statement identity conflict.")

    return len(rows)

def upsert_historical_temporal_facts(cur, facts):
    """Bulk persist artist or entity temporal statements."""

    if not facts:
        return 0

    rows = []
    statement_ids = set()

    for fact in facts:

        artist_id = fact.get("artist_id")
        entity_id = fact.get("entity_id")

        if (artist_id is None) == (entity_id is None):
            raise ValueError(
                "Temporal facts require exactly one subject."
            )

        statement_id = fact["wikidata_statement_id"]

        if statement_id in statement_ids:
            raise ValueError(
                "Duplicate temporal statement identity in batch."
            )

        statement_ids.add(statement_id)

        rows.append({
            **fact,
            "artist_id": artist_id,
            "entity_id": entity_id,
            "raw_time": Jsonb(fact["raw_time"]),
            "qualifiers": Jsonb(fact["qualifiers"]),
            "source_references": Jsonb(
                fact["source_references"]
            ),
        })

    cur.executemany("""
        INSERT INTO historical_temporal_facts (
            artist_id,
            entity_id,
            wikidata_statement_id,
            property_id,
            property_name,
            time_value,
            time_precision,
            calendar_model,
            statement_rank,
            raw_time,
            qualifiers,
            source_references,
            source_name,
            source_url
        )
        VALUES (
            %(artist_id)s,
            %(entity_id)s,
            %(wikidata_statement_id)s,
            %(property_id)s,
            %(property_name)s,
            %(time_value)s,
            %(time_precision)s,
            %(calendar_model)s,
            %(statement_rank)s,
            %(raw_time)s,
            %(qualifiers)s,
            %(source_references)s,
            %(source_name)s,
            %(source_url)s
        )
        ON CONFLICT (wikidata_statement_id)
        DO UPDATE SET
            property_id = EXCLUDED.property_id,
            property_name = EXCLUDED.property_name,
            time_value = EXCLUDED.time_value,
            time_precision = EXCLUDED.time_precision,
            calendar_model = EXCLUDED.calendar_model,
            statement_rank = EXCLUDED.statement_rank,
            raw_time = EXCLUDED.raw_time,
            qualifiers = EXCLUDED.qualifiers,
            source_references = EXCLUDED.source_references,
            source_url = EXCLUDED.source_url,
            updated_at = CURRENT_TIMESTAMP
        WHERE historical_temporal_facts.artist_id
            IS NOT DISTINCT FROM EXCLUDED.artist_id
          AND historical_temporal_facts.entity_id
            IS NOT DISTINCT FROM EXCLUDED.entity_id
    """, rows)

    if cur.rowcount != len(rows):
        raise ValueError(
            "Temporal statement identity conflict."
        )

    return len(rows)

def upsert_historical_entity_relationships(
    cur,
    relationships,
    entity_ids,
):
    """Bulk persist explicit entity-to-entity relationships."""

    if not relationships:
        return 0

    rows = [
        {
            **relationship,

            "source_entity_id": entity_ids[
                relationship["source_wikidata_id"]
            ],

            "target_entity_id": entity_ids[
                relationship["target_wikidata_id"]
            ],

            "qualifiers": Jsonb(
                relationship["qualifiers"]
            ),

            "source_references": Jsonb(
                relationship["source_references"]
            ),
        }
        for relationship in relationships
    ]

    cur.executemany("""
        INSERT INTO historical_entity_relationships (
            source_entity_id,
            target_entity_id,
            wikidata_statement_id,
            property_id,
            relationship_type,
            statement_rank,
            qualifiers,
            source_references,
            source_name,
            source_url
        )
        VALUES (
            %(source_entity_id)s,
            %(target_entity_id)s,
            %(wikidata_statement_id)s,
            %(property_id)s,
            %(relationship_type)s,
            %(statement_rank)s,
            %(qualifiers)s,
            %(source_references)s,
            %(source_name)s,
            %(source_url)s
        )
        ON CONFLICT (wikidata_statement_id)
        DO UPDATE SET
            target_entity_id = EXCLUDED.target_entity_id,
            property_id = EXCLUDED.property_id,
            relationship_type = EXCLUDED.relationship_type,
            statement_rank = EXCLUDED.statement_rank,
            qualifiers = EXCLUDED.qualifiers,
            source_references = EXCLUDED.source_references,
            source_url = EXCLUDED.source_url,
            updated_at = CURRENT_TIMESTAMP

        WHERE historical_entity_relationships.source_entity_id
            = EXCLUDED.source_entity_id
    """, rows)

    if cur.rowcount != len(rows):
        raise ValueError(
            "Historical entity relationship identity conflict."
        )

    return len(rows)