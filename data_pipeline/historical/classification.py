from data_pipeline.historical.extraction import (
    extract_valid_claims,
)


def extract_classification_ids(entity, property_id):
    """Extract unique classification identities."""

    identities = set()

    for claim, value in extract_valid_claims(
        entity,
        property_id,
        "wikibase-item",
    ):

        qid = value.get("id")

        if qid:
            identities.add(qid)

    return sorted(identities)


def extract_entity_classification(entity):
    """Extract explicit entity classification information."""

    return {
        "wikidata_id": entity["id"],
        "instance_of": extract_classification_ids(
            entity, "P31"
        ),
        "subclass_of": extract_classification_ids(
            entity, "P279"
        ),
    }


def resolve_entity_categories(
    classification,
    category_roots,
    parent_lookup=None,
):
    """Resolve categories through known classification ancestors."""

    if parent_lookup is None:
        parent_lookup = {}

    visited = set()

    pending = list(
        classification.get("instance_of", [])
    ) + list(
        classification.get("subclass_of", [])
    )

    while pending:

        current = pending.pop()

        if current in visited:
            continue

        visited.add(current)

        pending.extend(
            parent_lookup.get(current, [])
        )

    categories = {
        category
        for category, roots in category_roots.items()
        if visited.intersection(roots)
    }

    return sorted(categories)

def refine_entity_categories(categories):
    """Apply conservative functional classification rules."""

    categories = set(categories)

    # Musical software should not automatically be
    # treated as physical instrumentation.

    if "music_technology" in categories:
        categories.discard("musical_instrument")

    # Prevent broad occurrence ancestry from treating
    # people or musical groups as event instances.

    if categories.intersection({
        "person",
        "musical_group",
    }):
        categories.discard("event")

    return sorted(categories)