from data_pipeline.historical.extraction import (
    extract_artist_statements,
    extract_artist_temporal_facts,
    extract_entity_temporal_facts,
)

from data_pipeline.historical.repository import (
    upsert_historical_entities,
    upsert_historical_statements,
    upsert_historical_temporal_facts,
)


def load_cached_artist_records(cur):
    """Retrieve the latest matching Wikidata record per artist."""

    cur.execute("""
        SELECT DISTINCT ON (a.artist_id)
            a.artist_id,
            a.wikidata_id,
            s.raw_data
        FROM artists a
        JOIN artist_source_records s
            ON a.artist_id = s.artist_id
        WHERE LOWER(s.source_name) = 'wikidata'
          AND s.external_id = a.wikidata_id
        ORDER BY
            a.artist_id,
            s.retrieved_at DESC
    """)

    return cur.fetchall()


def extract_cached_history(records):
    """Extract historical and temporal statements from cached data."""

    statements = []
    temporal_facts = []
    artist_ids = set()
    statement_ids = set()
    temporal_ids = set()

    for artist_id, qid, raw in records:

        entity = raw.get("entities", {}).get(qid)

        if not entity or entity.get("id") != qid:
            raise ValueError(
                f"Cached artist identity mismatch: {artist_id}"
            )

        if artist_id in artist_ids:
            raise ValueError(
                f"Duplicate cached artist: {artist_id}"
            )

        artist_ids.add(artist_id)

        artist_statements = extract_artist_statements(
            artist_id, entity
        )

        artist_temporal_facts = extract_artist_temporal_facts(
            artist_id, entity
        )

        for statement in artist_statements:

            sid = statement["wikidata_statement_id"]

            if sid in statement_ids:
                raise ValueError(
                    f"Duplicate historical statement: {sid}"
                )

            statement_ids.add(sid)
            statements.append(statement)

        for fact in artist_temporal_facts:

            sid = fact["wikidata_statement_id"]

            if sid in temporal_ids:
                raise ValueError(
                    f"Duplicate temporal statement: {sid}"
                )

            temporal_ids.add(sid)
            temporal_facts.append(fact)

    if statement_ids & temporal_ids:
        raise ValueError(
            "Entity and temporal statement identity collision."
        )

    return statements, temporal_facts


def load_cached_entity_labels(cur, qids):
    """Resolve available labels without external API requests."""

    if not qids:
        return {}

    cur.execute("""
        SELECT DISTINCT ON (wikidata_id)
            wikidata_id,
            label
        FROM wikidata_entity_labels
        WHERE wikidata_id = ANY(%s)
          AND LOWER(TRIM(label)) NOT IN ('unknown', '')
          AND label <> wikidata_id
        ORDER BY
            wikidata_id,
            (language = 'en') DESC,
            retrieved_at DESC
    """, (list(qids),))

    labels = dict(cur.fetchall())

    # Reuse labels from the original historical fact table.
    missing = sorted(set(qids) - set(labels))

    if missing:
        cur.execute("""
            SELECT DISTINCT ON (value_wikidata_id)
                value_wikidata_id,
                value_label
            FROM artist_wikidata_facts
            WHERE value_wikidata_id = ANY(%s)
              AND LOWER(TRIM(value_label)) NOT IN ('unknown', '')
              AND value_label <> value_wikidata_id
            ORDER BY
                value_wikidata_id,
                retrieved_at DESC,
                fact_id DESC
        """, (missing,))

        labels.update(dict(cur.fetchall()))

    return labels


def persist_cached_history(cur, records, batch_size=1000):
    """Persist historical statements within an existing transaction."""

    if batch_size < 1:
        raise ValueError("Batch size must be positive.")

    statements, temporal_facts = extract_cached_history(
        records
    )

    target_ids = sorted({
        row["target_wikidata_id"]
        for row in statements
    })

    labels = load_cached_entity_labels(
        cur, target_ids
    )

    entities = [
        {
            "wikidata_id": qid,
            "label": labels.get(qid),
            "description": None,
            "entity_type": None,
        }
        for qid in target_ids
    ]

    entity_ids = {}

    for start in range(0, len(entities), batch_size):

        batch = entities[start:start + batch_size]

        entity_ids.update(
            upsert_historical_entities(cur, batch)
        )

    if set(entity_ids) != set(target_ids):
        raise ValueError("Incomplete entity identity resolution.")

    statement_count = 0

    for start in range(0, len(statements), batch_size):

        batch = statements[start:start + batch_size]

        statement_count += upsert_historical_statements(
            cur,
            batch,
            entity_ids,
        )

    temporal_count = 0

    for start in range(0, len(temporal_facts), batch_size):

        batch = temporal_facts[start:start + batch_size]

        temporal_count += upsert_historical_temporal_facts(
            cur,
            batch,
        )

    return {
        "cached_artists": len(records),
        "historical_entities": len(entity_ids),
        "historical_statements": statement_count,
        "temporal_statements": temporal_count,
        "resolved_labels": len(labels),
        "unresolved_labels": len(target_ids) - len(labels),
    }

def recover_local_entity_metadata(cur):
    """Recover unresolved entity metadata from local artist records."""

    cur.execute("""
        SELECT wikidata_id
        FROM historical_entities
        WHERE label IS NULL
    """)

    missing = {row[0] for row in cur.fetchall()}

    if not missing:
        return {
            "recovered_labels": 0,
            "recovered_descriptions": 0,
            "remaining_unresolved": 0,
        }

    cur.execute("""
        SELECT wikidata_id, name
        FROM artists
        WHERE wikidata_id = ANY(%s)
          AND name IS NOT NULL
          AND TRIM(name) <> ''
    """, (sorted(missing),))

    artist_labels = dict(cur.fetchall())

    raw_labels = {}
    raw_descriptions = {}

    for artist_id, qid, raw in load_cached_artist_records(cur):

        for entity_qid, entity in raw.get(
            "entities", {}
        ).items():

            if entity_qid not in missing:
                continue

            if entity.get("id") != entity_qid:
                continue

            labels = entity.get("labels", {})

            for language in ("en", "mul"):

                label = labels.get(
                    language, {}
                ).get("value")

                if label and label.strip():
                    raw_labels[entity_qid] = label
                    break

            description = entity.get(
                "descriptions", {}
            ).get("en", {}).get("value")

            if description:
                raw_descriptions[entity_qid] = description

    combined_labels = {
        **artist_labels,
        **raw_labels,
    }

    recovered_qids = sorted(
        set(combined_labels) | set(raw_descriptions)
    )

    rows = [
        {
            "wikidata_id": qid,
            "label": combined_labels.get(qid),
            "description": raw_descriptions.get(qid),
        }
        for qid in recovered_qids
    ]

    cur.executemany("""
        UPDATE historical_entities
        SET
            label = COALESCE(
                historical_entities.label,
                %(label)s
            ),
            description = COALESCE(
                historical_entities.description,
                %(description)s
            ),
            updated_at = CURRENT_TIMESTAMP
        WHERE wikidata_id = %(wikidata_id)s
    """, rows)

    cur.execute("""
        SELECT COUNT(*)
        FROM historical_entities
        WHERE label IS NULL
    """)

    remaining = cur.fetchone()[0]

    return {
        "recovered_labels": len(missing) - remaining,
        "recovered_descriptions": len(raw_descriptions),
        "remaining_unresolved": remaining,
    }

def recover_local_entity_sources(cur):
    """Reuse cached artist responses as historical entity sources."""

    from psycopg.types.json import Jsonb

    cur.execute("""
        SELECT wikidata_id, entity_id
        FROM historical_entities
    """)

    entity_ids = dict(cur.fetchall())

    cur.execute("""
        SELECT external_id
        FROM historical_entity_source_records
        WHERE source_name = 'Wikidata'
    """)

    existing = {row[0] for row in cur.fetchall()}

    cur.execute("""
        SELECT DISTINCT ON (a.artist_id)
            a.wikidata_id,
            s.raw_data,
            s.retrieved_at
        FROM artists a
        JOIN artist_source_records s
            ON a.artist_id = s.artist_id
        WHERE LOWER(s.source_name) = 'wikidata'
          AND s.external_id = a.wikidata_id
        ORDER BY
            a.artist_id,
            s.retrieved_at DESC
    """)

    records = cur.fetchall()

    recovered = {}

    for qid, raw, retrieved_at in records:

        if qid not in entity_ids or qid in existing:
            continue

        entity = raw.get("entities", {}).get(qid)

        if not entity or entity.get("id") != qid:
            continue

        recovered[qid] = {
            "entity_id": entity_ids[qid],
            "external_id": qid,
            "raw_data": Jsonb(entity),
            "retrieved_at": retrieved_at,
        }

    if recovered:
        cur.executemany("""
            INSERT INTO historical_entity_source_records (
                entity_id,
                source_name,
                external_id,
                raw_data,
                retrieved_at
            )
            VALUES (
                %(entity_id)s,
                'Wikidata',
                %(external_id)s,
                %(raw_data)s,
                %(retrieved_at)s
            )
            ON CONFLICT (
                entity_id,
                source_name,
                external_id
            )
            DO NOTHING
        """, list(recovered.values()))

    cur.execute("""
        SELECT COUNT(DISTINCT entity_id)
        FROM historical_entity_source_records
        WHERE source_name = 'Wikidata'
    """)

    cached = cur.fetchone()[0]

    return {
        "historical_entities": len(entity_ids),
        "previously_cached": len(existing),
        "newly_cached": len(recovered),
        "total_cached": cached,
        "remaining_uncached": len(entity_ids) - cached,
    }

def persist_internal_entity_graph(cur, batch_size=1000):
    """Persist relationships between existing historical entities."""

    from data_pipeline.historical.relationships import (
        extract_entity_relationships,
    )

    from data_pipeline.historical.repository import (
        upsert_historical_entity_relationships,
    )

    if batch_size < 1:
        raise ValueError("Batch size must be positive.")

    cur.execute("""
        SELECT wikidata_id, entity_id
        FROM historical_entities
    """)

    entity_ids = dict(cur.fetchall())

    cur.execute("""
        SELECT wikidata_statement_id
        FROM historical_statements
    """)

    artist_statement_ids = {
        row[0] for row in cur.fetchall()
    }

    cur.execute("""
        SELECT
            e.wikidata_id,
            s.raw_data
        FROM historical_entity_source_records s
        JOIN historical_entities e
            ON s.entity_id = e.entity_id
        WHERE s.source_name = 'Wikidata'
        ORDER BY e.entity_id
    """)

    records = cur.fetchall()

    relationships = []
    statement_ids = set()

    external_count = 0
    overlapping_count = 0
    qualified_count = 0
    referenced_count = 0

    for qid, entity in records:

        if entity.get("id") != qid:
            raise ValueError(
                f"Historical source identity mismatch: {qid}"
            )

        for row in extract_entity_relationships(entity):

            sid = row["wikidata_statement_id"]

            if sid in statement_ids:
                raise ValueError(
                    f"Duplicate relationship identity: {sid}"
                )

            statement_ids.add(sid)

            if row["target_wikidata_id"] not in entity_ids:
                external_count += 1
                continue

            relationships.append(row)

            if sid in artist_statement_ids:
                overlapping_count += 1

            if row["qualifiers"]:
                qualified_count += 1

            if row["source_references"]:
                referenced_count += 1

    persisted = 0

    for start in range(0, len(relationships), batch_size):

        batch = relationships[start:start + batch_size]

        persisted += upsert_historical_entity_relationships(
            cur,
            batch,
            entity_ids,
        )

    return {
        "cached_entities": len(records),
        "total_extracted_relationships": len(statement_ids),
        "internal_relationships": persisted,
        "deferred_external_relationships": external_count,
        "overlapping_artist_statements": overlapping_count,
        "internal_relationships_with_qualifiers": qualified_count,
        "internal_relationships_with_references": referenced_count,
    }

def persist_entity_categories(cur, batch_size=1000):
    """Resolve and persist historical ontology classifications."""

    from collections import Counter

    from data_pipeline.historical.classification import (
        extract_entity_classification,
        resolve_entity_categories,
        refine_entity_categories,
    )

    from data_pipeline.historical.ontology import (
        CATEGORY_ROOTS,
    )

    if batch_size < 1:
        raise ValueError("Batch size must be positive.")

    cur.execute("""
        SELECT
            e.entity_id,
            e.wikidata_id,
            s.raw_data
        FROM historical_entity_source_records s
        JOIN historical_entities e
            ON e.entity_id = s.entity_id
        WHERE s.source_name = 'Wikidata'
    """)

    classifications = {}
    entity_ids = {}
    parent_lookup = {}

    for entity_id, qid, entity in cur:

        if entity.get("id") != qid:
            raise ValueError(
                f"Historical entity identity mismatch: {qid}"
            )

        classification = extract_entity_classification(
            entity
        )

        classifications[qid] = classification
        entity_ids[qid] = entity_id

        parent_lookup[qid] = classification[
            "subclass_of"
        ]

    assignments = []
    categorized = 0
    category_counts = Counter()

    for qid, classification in classifications.items():

        categories = set(
            resolve_entity_categories(
                classification,
                CATEGORY_ROOTS,
                parent_lookup,
            )
        )

        # Include entities that are themselves ontology roots.
        for category, roots in CATEGORY_ROOTS.items():
            if qid in roots:
                categories.add(category)

        categories = refine_entity_categories(categories)

        if categories:
            categorized += 1

        for category in categories:

            assignments.append((
                entity_ids[qid],
                category,
                "ontology",
                "1.0",
            ))

            category_counts[category] += 1

    # Replace previous automated assignments while
    # preserving manually assigned categories.

    cur.execute("""
        DELETE FROM historical_entity_categories
        WHERE classification_method = 'ontology'
    """)

    for start in range(0, len(assignments), batch_size):

        batch = assignments[start:start + batch_size]

        cur.executemany("""
            INSERT INTO historical_entity_categories (
                entity_id,
                category,
                classification_method,
                ontology_version
            )
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (entity_id, category)
            DO NOTHING
        """, batch)

    return {
        "evaluated_entities": len(classifications),
        "categorized_entities": categorized,
        "uncategorized_entities": (
            len(classifications) - categorized
        ),
        "configured_categories": len(CATEGORY_ROOTS),
        "generated_assignments": len(assignments),
        "category_distribution": dict(category_counts),
    }

def persist_entity_temporal_facts(cur, batch_size=1000):
    """Persist cached entity temporal evidence without duplication."""

    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    cur.execute("""
        SELECT
            t.wikidata_statement_id,
            t.artist_id,
            t.entity_id,
            COALESCE(a.wikidata_id, e.wikidata_id),
            t.property_id
        FROM historical_temporal_facts t
        LEFT JOIN artists a
            ON t.artist_id = a.artist_id
        LEFT JOIN historical_entities e
            ON t.entity_id = e.entity_id
    """)

    existing = {
        row[0]: row[1:]
        for row in cur.fetchall()
    }

    cur.execute("""
        SELECT
            e.entity_id,
            e.wikidata_id,
            s.raw_data
        FROM historical_entities e
        JOIN historical_entity_source_records s
            ON e.entity_id = s.entity_id
        WHERE LOWER(s.source_name) = 'wikidata'
        ORDER BY e.entity_id
    """)

    records = cur.fetchall()

    facts_to_persist = []
    seen_entities = set()
    seen_statements = set()
    entities_with_dates = set()

    new_facts = 0
    existing_artist_facts = 0
    existing_entity_facts = 0
    referenced = 0
    qualified = 0

    for entity_id, qid, raw in records:

        if raw.get("id") != qid:
            raise ValueError(
                f"Cached entity identity mismatch: {qid}"
            )

        if entity_id in seen_entities:
            raise ValueError(
                f"Duplicate cached entity: {qid}"
            )

        seen_entities.add(entity_id)

        facts = extract_entity_temporal_facts(
            entity_id,
            raw,
        )

        for fact in facts:

            statement_id = fact["wikidata_statement_id"]

            if statement_id in seen_statements:
                raise ValueError(
                    f"Duplicate temporal statement: {statement_id}"
                )

            seen_statements.add(statement_id)
            entities_with_dates.add(entity_id)

            referenced += bool(fact["source_references"])
            qualified += bool(fact["qualifiers"])

            if statement_id in existing:

                (
                    existing_artist,
                    existing_entity,
                    existing_qid,
                    existing_property,
                ) = existing[statement_id]

                if (
                    existing_qid != qid
                    or existing_property != fact["property_id"]
                ):
                    raise ValueError(
                        f"Temporal identity conflict: {statement_id}"
                    )

                if existing_artist is not None:

                    existing_artist_facts += 1

                    continue

                if existing_entity != entity_id:
                    raise ValueError(
                        f"Temporal subject conflict: {statement_id}"
                    )

                existing_entity_facts += 1

            else:

                new_facts += 1

            facts_to_persist.append(fact)

    persisted = 0

    for offset in range(
        0,
        len(facts_to_persist),
        batch_size,
    ):

        batch = facts_to_persist[
            offset:offset + batch_size
        ]

        persisted += upsert_historical_temporal_facts(
            cur,
            batch,
        )

    if persisted != len(facts_to_persist):
        raise ValueError(
            "Temporal persistence totals do not reconcile."
        )

    if len(seen_statements) != (
        new_facts
        + existing_artist_facts
        + existing_entity_facts
    ):
        raise ValueError(
            "Temporal extraction totals do not reconcile."
        )

    return {
        "cached_entities": len(records),
        "extracted_temporal_statements": len(seen_statements),
        "entities_with_temporal_evidence": len(entities_with_dates),
        "new_entity_facts": new_facts,
        "existing_artist_facts": existing_artist_facts,
        "existing_entity_facts": existing_entity_facts,
        "persisted_entity_facts": persisted,
        "statements_with_references": referenced,
        "statements_with_qualifiers": qualified,
    }