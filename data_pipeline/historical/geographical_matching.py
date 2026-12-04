from data_pipeline.historical.geographical_recovery import (
    recover_administrative_entities,
)

from data_pipeline.historical.geography import (
    build_geographical_adjacency,
    filter_geographical_relationships,
    load_geographical_entity_ids,
    load_geographical_relationships,
    traverse_geographical_hierarchy,
)


GEOGRAPHICAL_PRIORITY = {
    "exact": 3,
    "valid": 2,
    "undated": 1,
}


def load_geographical_matching_index(cur):
    """Load eligible geographical relationships for matching."""

    relationships = load_geographical_relationships(cur)

    eligible_ids = load_geographical_entity_ids(cur)

    cur.execute("""
        SELECT DISTINCT entity_id
        FROM historical_entity_categories
        WHERE category IN (
            'person',
            'musical_group',
            'organization',
            'educational_institution',
            'music_industry',
            'musical_work',
            'musical_release',
            'event',
            'structural'
        )
    """)

    excluded_ids = {
        row[0] for row in cur.fetchall()
    }

    expanded_ids = recover_administrative_entities(
        relationships,
        eligible_ids,
        excluded_ids=excluded_ids,
    )

    filtered = filter_geographical_relationships(
        relationships,
        expanded_ids,
    )

    return build_geographical_adjacency(filtered)


def get_geographical_candidates(
    entity_id,
    year,
    adjacency,
    max_depth=5,
):
    """Retrieve exact and eligible ancestor locations."""

    candidates = {
        entity_id: {
            "source_entity_id": entity_id,
            "target_entity_id": entity_id,
            "depth": 0,
            "entity_path": [entity_id],
            "relationships": [],
            "relationship_validities": [],
            "validity": "exact",
            "year": year,
        }
    }

    traversal = traverse_geographical_hierarchy(
        entity_id,
        adjacency,
        year=year,
        max_depth=max_depth,
        include_uncertain=True,
    )

    for path in traversal["paths"]:

        validity = path["validity"]

        if validity not in {"valid", "undated"}:
            continue

        target = path["target_entity_id"]

        previous = candidates.get(target)

        if previous is None:
            candidates[target] = path
            continue

        current_priority = (
            GEOGRAPHICAL_PRIORITY[validity],
            -path["depth"],
        )

        previous_priority = (
            GEOGRAPHICAL_PRIORITY[previous["validity"]],
            -previous["depth"],
        )

        if current_priority > previous_priority:
            candidates[target] = path

    return {
        "candidates": candidates,
        "truncated": traversal["truncated"],
    }


def adjust_evidence_level(evidence_level, geographical_path):
    """Account for uncertainty in geographical containment."""

    validity = geographical_path["validity"]

    if validity in {"exact", "valid"}:
        return evidence_level

    if validity == "undated":

        return {
            "strong": "moderate",
            "moderate": "contextual",
            "contextual": "contextual",
        }[evidence_level]

    raise ValueError(
        "Unsupported geographical path validity."
    )