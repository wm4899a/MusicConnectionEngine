from data_pipeline.historical.activity import (
    infer_artist_activity,
)

from data_pipeline.historical.geography import (
    extract_qualifier_intervals,
)

from data_pipeline.historical.context_repository import (
    evaluate_temporal_overlap,
)

from data_pipeline.historical.geographical_matching import (
    get_geographical_candidates,
    adjust_evidence_level,
)

from data_pipeline.historical.temporal_matching import (
    get_context_temporal_evidence,
)


ACTIVITY_LOCATION_PROPERTIES = {
    "work_location",
    "residence",
}

ORIGIN_LOCATION_PROPERTIES = {
    "birthplace",
    "country_of_origin",
}

TEMPORAL_QUALIFIERS = {
    "P580",
    "P582",
    "P585",
}

EVIDENCE_PRIORITY = {
    "strong": 3,
    "moderate": 2,
    "contextual": 1,
}


def resolve_location_interval(location):
    """Resolve explicitly dated geographical evidence."""

    qualifiers = location.get("qualifiers") or {}

    if not isinstance(qualifiers, dict):
        return {
            "status": "uncertain",
            "interval": None,
        }

    if not TEMPORAL_QUALIFIERS.intersection(qualifiers):
        return {
            "status": "undated",
            "interval": None,
        }

    try:
        starts = extract_qualifier_intervals(
            qualifiers, "P580"
        )

        ends = extract_qualifier_intervals(
            qualifiers, "P582"
        )

        points = extract_qualifier_intervals(
            qualifiers, "P585"
        )

    except (TypeError, ValueError, AttributeError):
        return {
            "status": "uncertain",
            "interval": None,
        }

    # Reject unsupported or malformed temporal intervals.
    if any(
        interval is None
        for interval in starts + ends + points
    ):
        return {
            "status": "uncertain",
            "interval": None,
        }

    if (
        "P585" in qualifiers
        and "P580" not in qualifiers
        and "P582" not in qualifiers
        and len(points or []) == 1
    ):

        point = points[0]

        if point.start_year == point.end_year:

            return {
                "status": "dated",
                "interval": (
                    point.start_year,
                    point.end_year,
                ),
            }

    if (
        "P585" not in qualifiers
        and len(starts or []) == 1
        and len(ends or []) == 1
    ):

        start = starts[0]
        end = ends[0]

        # Require unambiguous year boundaries.
        if (
            start.start_year == start.end_year
            and end.start_year == end.end_year
            and start.start_year <= end.end_year
        ):

            return {
                "status": "dated",
                "interval": (
                    start.start_year,
                    end.end_year,
                ),
            }

    return {
        "status": "uncertain",
        "interval": None,
    }


def match_location_to_scope(
    location,
    activity,
    scope,
):
    """Evaluate a geographical and temporal context match."""

    if (
        location["entity_id"]
        != scope["geographical_entity_id"]
    ):
        return None

    if activity.get("boundary_conflicts"):
        return None

    property_name = location["property_name"]

    if property_name not in (
        ACTIVITY_LOCATION_PROPERTIES
        | ORIGIN_LOCATION_PROPERTIES
    ):
        return None

    scope_start = scope["start_year"]
    scope_end = scope["end_year"]

    if scope_start is None or scope_end is None:
        return None

    location_time = resolve_location_interval(location)

    overlapping_years = [
        year
        for year in activity["plausible_release_years"]
        if scope_start <= year <= scope_end
    ]

    evidence_level = None
    temporal_overlap = None

    if (
        property_name in ACTIVITY_LOCATION_PROPERTIES
        and location_time["status"] == "dated"
    ):

        start, end = location_time["interval"]

        # Restrict documented presence to the known lifespan.
        boundaries = activity["boundaries"]

        birth = boundaries["birth"]["interval"]
        death = boundaries["death"]["interval"]

        if birth is not None:
            start = max(start, birth[1])

        if death is not None:
            end = min(end, death[0])

        if start > end:
            return None

        temporal_overlap = evaluate_temporal_overlap(
            start,
            end,
            scope_start,
            scope_end,
        )

        if temporal_overlap["status"] != "overlap":
            return None

        evidence_level = "strong"

    elif location_time["status"] == "undated":

        if not overlapping_years:
            return None

        if property_name in ACTIVITY_LOCATION_PROPERTIES:
            evidence_level = "moderate"

        elif property_name in ORIGIN_LOCATION_PROPERTIES:
            evidence_level = "contextual"

    if evidence_level is None:
        return None

    return {
        "artist_id": activity["artist_id"],
        "context_entity_id": scope["context_entity_id"],
        "context_type": scope["context_type"],
        "context_label": scope["context_label"],
        "scope_id": scope["scope_id"],
        "scope_type": scope["scope_type"],
        "geographical_entity_id": scope[
            "geographical_entity_id"
        ],
        "geographical_label": scope["geographical_label"],
        "evidence_level": evidence_level,
        "location_property": property_name,
        "location_evidence": location,
        "location_interval": location_time["interval"],
        "temporal_overlap": temporal_overlap,
        "overlapping_release_years": overlapping_years,
        "scope_evidence": scope,
        "relationship_type": "shared_historical_context",
        "causal_influence_established": False,
    }


def match_artist_contexts(profile, scope_index):
    """Find historical contexts supported by artist evidence."""

    activity = infer_artist_activity(profile)

    matches = []

    for location in profile["locations"]:

        candidates = scope_index.get(
            location["entity_id"], []
        )

        for scope in candidates:

            match = match_location_to_scope(
                location,
                activity,
                scope,
            )

            if match is not None:
                matches.append(match)

    return sorted(
        matches,
        key=lambda match: (
            -EVIDENCE_PRIORITY[match["evidence_level"]],
            match["context_entity_id"],
            match["scope_id"],
        ),
    )

def match_artist_contexts_hierarchical(
    profile,
    scope_index,
    geographical_adjacency,
    max_depth=5,
    include_career_intervals=False,
    *,
    recover_temporal_conflicts=False,
):
    """Match historical contexts through geographical ancestry."""

    activity = (
        infer_artist_activity(
            profile,
            recover_conflicts=True,
        )
        if recover_temporal_conflicts
        else infer_artist_activity(profile)
    )

    if activity["boundary_conflicts"]:
        return []

    matches = []

    for location in profile["locations"]:

        property_name = location["property_name"]

        if property_name not in (
            ACTIVITY_LOCATION_PROPERTIES
            | ORIGIN_LOCATION_PROPERTIES
        ):
            continue

        location_time = resolve_location_interval(location)

        if location_time["status"] == "uncertain":
            continue

        # Evaluate each historical scope at relevant years,
        # rather than using present-day containment.
        for scopes in scope_index.values():

            for scope in scopes:

                scope_start = scope["start_year"]
                scope_end = scope["end_year"]

                if scope_start is None or scope_end is None:
                    continue

                if (
                    location_time["status"] == "dated"
                    and property_name in ACTIVITY_LOCATION_PROPERTIES
                ):

                    start, end = location_time["interval"]

                    birth = activity["boundaries"]["birth"]["interval"]
                    death = activity["boundaries"]["death"]["interval"]

                    if birth is not None:
                        start = max(start, birth[1])

                    if death is not None:
                        end = min(end, death[0])

                    years = range(
                        max(start, scope_start),
                        min(end, scope_end) + 1,
                    )


                elif location_time["status"] == "undated":

                    years = {

                        year

                        for year in activity["plausible_release_years"]

                        if scope_start <= year <= scope_end

                    }

                    if include_career_intervals:

                        temporal_evidence = (

                            get_context_temporal_evidence(

                                activity, scope

                            )

                        )

                        if temporal_evidence is not None:

                            overlap = temporal_evidence[

                                "career_overlap"

                            ]

                            if overlap is not None:
                                years.update(range(

                                    overlap["overlap_start"],

                                    overlap["overlap_end"] + 1,

                                ))

                    years = sorted(years)


                else:

                    continue

                matching_paths = []

                for year in years:

                    result = get_geographical_candidates(
                        location["entity_id"],
                        year,
                        geographical_adjacency,
                        max_depth=max_depth,
                    )

                    path = result["candidates"].get(
                        scope["geographical_entity_id"]
                    )

                    if path is not None:

                        matching_paths.append({
                            **path,
                            "traversal_truncated": result["truncated"],
                        })

                if not matching_paths:
                    continue

                # Reuse the original matching rules.
                expanded_location = {
                    **location,
                    "entity_id": scope["geographical_entity_id"],
                }

                for path in matching_paths:

                    year = path["year"]

                    year_activity = {
                        **activity,
                        "plausible_release_years": [
                            release_year
                            for release_year in
                            activity["plausible_release_years"]
                            if release_year == year
                        ],
                    }

                    match = match_location_to_scope(
                        expanded_location,
                        year_activity,
                        scope,
                    )

                    temporal_evidence_type = (
                        "dated_location"
                        if location_time["status"] == "dated"
                        else "observed_release"
                    )

                    if (
                            match is None
                            and include_career_intervals
                            and location_time["status"] == "undated"
                    ):

                        year_scope = {
                            **scope,
                            "start_year": year,
                            "end_year": year,
                        }

                        evidence = get_context_temporal_evidence(
                            activity,
                            year_scope,
                        )

                        if (
                                evidence is not None
                                and evidence["career_overlap"] is not None
                        ):
                            match = {
                                "artist_id": activity["artist_id"],
                                "context_entity_id": scope[
                                    "context_entity_id"
                                ],
                                "context_type": scope["context_type"],
                                "context_label": scope["context_label"],
                                "scope_id": scope["scope_id"],
                                "scope_type": scope["scope_type"],
                                "geographical_entity_id": scope[
                                    "geographical_entity_id"
                                ],
                                "geographical_label": scope[
                                    "geographical_label"
                                ],
                                "evidence_level": "contextual",
                                "location_property": property_name,
                                "location_evidence": location,
                                "location_interval": None,
                                "temporal_overlap": None,
                                "overlapping_release_years": [],
                                "scope_evidence": scope,
                                "relationship_type": (
                                    "shared_historical_context"
                                ),
                                "causal_influence_established": False,
                                "career_evidence": evidence,
                            }

                            temporal_evidence_type = (
                                "documented_career_interval"
                            )

                    if match is None:
                        continue

                    level = adjust_evidence_level(
                        match["evidence_level"],
                        path,
                    )

                    matches.append({
                        **match,
                        "evidence_level": level,
                        "original_evidence_level": (
                            match["evidence_level"]
                        ),
                        "temporal_evidence_type": (
                            temporal_evidence_type
                        ),
                        "location_evidence": location,
                        "original_geographical_entity_id": (
                            location["entity_id"]
                        ),
                        "geographical_match_type": (
                            "exact"
                            if path["depth"] == 0
                            else "hierarchical"
                        ),
                        "geographical_path": path,
                        "matched_year": path["year"],
                        "overlapping_release_years": [
                            year
                            for year in match["overlapping_release_years"]
                            if year == path["year"]
                        ],
                        "temporal_overlap": (
                            evaluate_temporal_overlap(
                                path["year"],
                                path["year"],
                                scope_start,
                                scope_end,
                            )
                            if match["temporal_overlap"] is not None
                            else None
                        ),
                    })

    return sorted(
        matches,
        key=lambda match: (
            -EVIDENCE_PRIORITY[match["evidence_level"]],
            match["context_entity_id"],
            match["scope_id"],
            match["geographical_path"]["depth"],
            match["matched_year"],
        ),
    )
