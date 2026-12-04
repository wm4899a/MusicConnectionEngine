"""Recover geographical eligibility from administrative evidence."""

from collections import defaultdict, deque


def recover_administrative_entities(
    relationships,
    eligible_ids,
    excluded_ids=(),
):
    """Expand eligibility through explicit administrative ancestry.

    Only promote targets reachable from known geographical entities.
    Preserve existing eligibility and reject contradictory classifications.

    Eligibility does not establish temporal validity.
    """

    eligible = set(eligible_ids)
    excluded = set(excluded_ids)
    adjacency = defaultdict(set)

    for relationship in relationships:

        if relationship["relationship_type"] != "administrative_location":
            continue

        if relationship.get("statement_rank", "normal") not in {
            "normal", "preferred"
        }:
            continue

        if "P518" in relationship.get("qualifiers", {}):
            continue

        source = relationship["source_entity_id"]
        target = relationship["target_entity_id"]

        if source == target or target in excluded:
            continue

        adjacency[source].add(target)

    pending = deque(sorted(eligible))

    while pending:

        source = pending.popleft()

        for target in sorted(adjacency.get(source, ())):

            if target in eligible:
                continue

            eligible.add(target)
            pending.append(target)

    return eligible
