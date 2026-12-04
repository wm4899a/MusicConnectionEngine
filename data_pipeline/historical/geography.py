from data_pipeline.historical.temporal import (
    interpret_year_interval,
)
from collections import defaultdict, deque


GEOGRAPHICAL_HIERARCHY_TYPES = frozenset({
    "administrative_location",
    "country",
    "continent",
})

TEMPORAL_QUALIFIER_PROPERTIES = {
    "start_time": "P580",
    "end_time": "P582",
    "point_in_time": "P585",
}

SUPPORTED_CALENDAR = (
    "http://www.wikidata.org/entity/Q1985727"
)


def extract_qualifier_intervals(qualifiers, property_id):
    """Interpret temporal qualifiers as year intervals."""

    intervals = []

    for snak in qualifiers.get(property_id, []):

        if snak.get("snaktype") != "value":
            intervals.append(None)
            continue

        if snak.get("datatype") != "time":
            intervals.append(None)
            continue

        value = snak.get("datavalue", {}).get("value")

        if not isinstance(value, dict):
            intervals.append(None)
            continue

        if value.get("calendarmodel") != SUPPORTED_CALENDAR:
            intervals.append(None)
            continue

        try:

            interval = interpret_year_interval(value)

        except (ValueError, TypeError):

            interval = None

        intervals.append(interval)

    return intervals


def evaluate_geographical_validity(qualifiers, year):
    """Evaluate geographical membership at year-level precision."""

    if type(year) is not int or year <= 0:
        raise ValueError("Year must be a positive integer.")

    if not isinstance(qualifiers, dict):
        raise ValueError("Qualifiers must be a dictionary.")

    starts = extract_qualifier_intervals(
        qualifiers,
        "P580",
    )

    ends = extract_qualifier_intervals(
        qualifiers,
        "P582",
    )

    points = extract_qualifier_intervals(
        qualifiers,
        "P585",
    )

    if not any(
        pid in qualifiers
        for pid in TEMPORAL_QUALIFIER_PROPERTIES.values()
    ):
        return "undated"

    if not starts and not ends and not points:
        return "uncertain"

    if any(
        interval is None
        for interval in starts + ends + points
    ):
        return "uncertain"

    if any(
        qualifiers.get(pid) == []
        for pid in TEMPORAL_QUALIFIER_PROPERTIES.values()
    ):
        return "uncertain"

    # A statement with multiple boundaries may describe
    # separate periods or conflicting source evidence.

    if len(starts) > 1 or len(ends) > 1:
        return "uncertain"

    if points and (starts or ends):
        return "uncertain"

    if points:

        if any(
            interval.start_year <= year <= interval.end_year
            for interval in points
        ):
            return "valid"

        return "uncertain"

    start = starts[0] if starts else None
    end = ends[0] if ends else None

    if start and end:

        if start.end_year > end.start_year:
            return "uncertain"

    if start and year < start.start_year:
        return "invalid"

    if end and year > end.end_year:
        return "invalid"

    # A boundary year may contain a geographical transition.
    # Do not assume membership throughout that year.

    if start and year <= start.end_year:
        return "uncertain"

    if end and year >= end.start_year:
        return "uncertain"

    # Both boundaries support membership for this year.

    if start and end:
        return "valid"

    # An absent boundary does not establish an unlimited
    # historical period of membership.

    return "uncertain"

TRAVERSABLE_GEOGRAPHICAL_TYPES = frozenset({
    "administrative_location",
    "country",
})


def build_geographical_adjacency(relationships):
    """Build a directed geographical relationship index."""

    adjacency = defaultdict(list)

    for relationship in relationships:

        relationship_type = relationship[
            "relationship_type"
        ]

        if relationship_type not in (
            TRAVERSABLE_GEOGRAPHICAL_TYPES
        ):
            continue

        if relationship.get("statement_rank", "normal") not in {
            "normal",
            "preferred",
        }:
            continue

        source = relationship["source_entity_id"]
        target = relationship["target_entity_id"]

        if source == target:
            continue

        adjacency[source].append(relationship)

    return dict(adjacency)

def combine_geographical_validity(statuses):
    """Determine the combined validity of a geographical path."""

    if not statuses:
        raise ValueError("A path requires validity evidence.")

    allowed = {
        "valid",
        "invalid",
        "uncertain",
        "undated",
    }

    if any(status not in allowed for status in statuses):
        raise ValueError("Unknown geographical validity status.")

    if "invalid" in statuses:
        return "invalid"

    if "uncertain" in statuses:
        return "uncertain"

    if all(status == "valid" for status in statuses):
        return "valid"

    if all(status == "undated" for status in statuses):
        return "undated"

    return "uncertain"

def traverse_geographical_hierarchy(
    entity_id,
    adjacency,
    year=None,
    max_depth=5,
    include_uncertain=True,
    max_paths=1000,
):
    """Traverse geographical ancestry while preserving evidence."""

    if type(max_depth) is not int or not 0 <= max_depth <= 10:
        raise ValueError("Depth must be between 0 and 10.")

    if type(max_paths) is not int or max_paths <= 0:
        raise ValueError("Path limit must be a positive integer.")

    if year is not None:
        if type(year) is not int or year <= 0:
            raise ValueError("Year must be a positive integer.")

    queue = deque([
        (entity_id, (entity_id,), (), ())
    ])

    paths = []

    while queue:

        current, visited, evidence, statuses = (
            queue.popleft()
        )

        if len(evidence) >= max_depth:
            continue

        for relationship in adjacency.get(current, []):

            target = relationship["target_entity_id"]

            if target in visited:
                continue

            qualifiers = relationship.get(
                "qualifiers",
                {},
            )

            # Claims applying only to part of an entity
            # cannot establish containment of the whole.

            if "P518" in qualifiers:
                continue

            if year is None:

                status = "uncertain" if any(
                    pid in qualifiers
                    for pid in
                    TEMPORAL_QUALIFIER_PROPERTIES.values()
                ) else "undated"

            else:

                status = evaluate_geographical_validity(
                    qualifiers,
                    year,
                )

            if status == "invalid":
                continue

            next_visited = visited + (target,)
            next_evidence = evidence + (relationship,)
            next_statuses = statuses + (status,)

            path_status = combine_geographical_validity(
                next_statuses
            )

            if (
                not include_uncertain
                and path_status != "valid"
            ):
                continue

            if len(paths) >= max_paths:
                return {
                    "paths": paths,
                    "truncated": True,
                }

            paths.append({
                "source_entity_id": entity_id,
                "target_entity_id": target,
                "depth": len(next_evidence),
                "entity_path": list(next_visited),
                "relationships": list(next_evidence),
                "relationship_validities": list(next_statuses),
                "validity": path_status,
                "year": year,
            })

            # Country associations are terminal.
            # Do not infer containment through an entire
            # country's other geographical affiliations.

            if relationship["relationship_type"] != "country":

                queue.append((
                    target,
                    next_visited,
                    next_evidence,
                    next_statuses,
                ))

    return {
        "paths": paths,
        "truncated": False,
    }

def load_geographical_relationships(cur):
    """Load geographical relationships with original source evidence."""

    cur.execute("""
        SELECT
            r.source_entity_id,
            r.target_entity_id,
            r.relationship_type,
            r.wikidata_statement_id,
            r.statement_rank,
            r.qualifiers,
            r.source_references,
            r.source_name,
            r.source_url
        FROM historical_entity_relationships r
        WHERE r.relationship_type IN (
            'administrative_location',
            'country'
        )
        ORDER BY
            r.source_entity_id,
            r.target_entity_id,
            r.wikidata_statement_id
    """)

    columns = [
        "source_entity_id",
        "target_entity_id",
        "relationship_type",
        "wikidata_statement_id",
        "statement_rank",
        "qualifiers",
        "source_references",
        "source_name",
        "source_url",
    ]

    return [
        dict(zip(columns, row))
        for row in cur.fetchall()
    ]

def load_geographical_entity_ids(cur):
    """Load entities classified as geographical places."""

    cur.execute("""
        SELECT DISTINCT entity_id
        FROM historical_entity_categories
        WHERE category = 'geographic_place'
    """)

    return {
        row[0] for row in cur.fetchall()
    }


def filter_geographical_relationships(
    relationships,
    eligible_entity_ids,
):
    """Restrict containment to eligible geographical endpoints."""

    return [
        relationship
        for relationship in relationships
        if (
            relationship["source_entity_id"]
            in eligible_entity_ids
            and relationship["target_entity_id"]
            in eligible_entity_ids
            and relationship["relationship_type"]
            in TRAVERSABLE_GEOGRAPHICAL_TYPES
        )
    ]