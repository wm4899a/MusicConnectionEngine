from data_pipeline.historical.profile_repository import (
    fetch_dict_rows,
)


def load_approved_context_scopes(cur):
    """Retrieve reviewed historical contexts and their scopes."""

    cur.execute("""
        SELECT
            s.scope_id,
            s.context_entity_id,
            s.context_type,

            context.wikidata_id AS context_wikidata_id,
            context.label AS context_label,

            s.geographical_entity_id,

            geography.wikidata_id AS geographical_wikidata_id,
            geography.label AS geographical_label,

            s.scope_type,
            s.start_year,
            s.end_year,

            s.rationale AS scope_rationale,
            s.source_name AS scope_source_name,
            s.source_url AS scope_source_url,

            r.rationale AS context_rationale,
            r.source_name AS context_source_name,
            r.source_url AS context_source_url

        FROM historical_context_scopes s

        JOIN historical_context_registry r
            ON r.entity_id = s.context_entity_id
            AND r.context_type = s.context_type

        JOIN historical_entities context
            ON context.entity_id = s.context_entity_id

        JOIN historical_entities geography
            ON geography.entity_id = s.geographical_entity_id

        WHERE s.review_status = 'approved'
          AND r.review_status = 'approved'

        ORDER BY
            s.context_entity_id,
            s.context_type,
            s.scope_id
    """)

    return fetch_dict_rows(cur)


def index_context_scopes(scopes):
    """Index historical scopes by geographical identity."""

    index = {}

    for scope in scopes:

        entity_id = scope["geographical_entity_id"]

        index.setdefault(entity_id, []).append(scope)

    return index


def evaluate_temporal_overlap(
    activity_start,
    activity_end,
    scope_start,
    scope_end,
):
    """Evaluate overlap without assuming missing boundaries."""

    if any(
        year is None
        for year in (
            activity_start,
            activity_end,
            scope_start,
            scope_end,
        )
    ):
        return {
            "status": "uncertain",
            "overlap_start": None,
            "overlap_end": None,
            "overlap_years": None,
        }

    if activity_start > activity_end:
        raise ValueError("Reversed activity interval.")

    if scope_start > scope_end:
        raise ValueError("Reversed historical scope.")

    start = max(activity_start, scope_start)
    end = min(activity_end, scope_end)

    if start > end:
        return {
            "status": "no_overlap",
            "overlap_start": None,
            "overlap_end": None,
            "overlap_years": 0,
        }

    return {
        "status": "overlap",
        "overlap_start": start,
        "overlap_end": end,
        "overlap_years": end - start + 1,
    }