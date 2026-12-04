"""Conservative recovery of releases with conflicting date evidence."""

from itertools import product
from math import prod

from data_pipeline.historical.activity import (
    START_PROPERTIES,
    END_PROPERTIES,
    infer_artist_activity,
    classify_release_year,
)


MAX_BOUNDARY_COMBINATIONS = 4096


def build_boundary_options(profile, boundaries):
    """Preserve all supported alternatives for conflicting boundaries."""

    sources = {
        "career_start": (
            profile["activity_boundaries"],
            START_PROPERTIES,
        ),
        "career_end": (
            profile["activity_boundaries"],
            END_PROPERTIES,
        ),
        "birth": (
            profile["lifespan_boundaries"],
            {"birth_date"},
        ),
        "death": (
            profile["lifespan_boundaries"],
            {"death_date"},
        ),
    }

    options = {}

    for key, boundary in boundaries.items():

        if boundary["status"] != "conflicting":
            options[key] = [dict(boundary)]
            continue

        statements, properties = sources[key]

        intervals = {
            (statement["start_year"], statement["end_year"])
            for statement in statements
            if statement["property_name"] in properties
        }

        if not intervals:
            return None

        if any(
            not isinstance(start, int)
            or not isinstance(end, int)
            or start > end
            for start, end in intervals
        ):
            return None

        options[key] = [
            {
                "status": "resolved",
                "interval": interval,
            }
            for interval in sorted(intervals)
        ]

    return options


def build_boundary_scenarios(profile, boundaries):
    """Enumerate supported alternatives without selecting a favorite."""

    options = build_boundary_options(
        profile, boundaries
    )

    if options is None:
        return None

    keys = list(options)

    combination_count = prod(
        len(options[key]) for key in keys
    )

    if combination_count > MAX_BOUNDARY_COMBINATIONS:
        return None

    return [
        dict(zip(keys, combination))
        for combination in product(
            *(options[key] for key in keys)
        )
    ]


def recover_uncertain_releases(
    profile,
    *,
    activity=None,
):
    """Recover releases plausible under every supported alternative."""

    if activity is None:
        activity = infer_artist_activity(profile)

    if activity["boundary_conflicts"]:
        return []

    uncertain = [
        release
        for release in activity["classified_releases"]
        if release["activity_status"] == "uncertain_boundaries"
    ]

    if not uncertain:
        return []

    scenarios = build_boundary_scenarios(
        profile,
        activity["boundaries"],
    )

    if not scenarios:
        return []

    recovered = []

    for release in uncertain:

        year = release["release_year"]

        if not all(
            classify_release_year(year, scenario)
            == "plausible_release"
            for scenario in scenarios
        ):
            continue

        recovered.append({
            **release,
            "original_activity_status": "uncertain_boundaries",
            "activity_status": "plausible_release",
            "recovery_method": "universal_boundary_compatibility",
            "evaluated_boundary_combinations": len(scenarios),
            "boundary_alternatives": build_boundary_options(
                profile,
                activity["boundaries"],
            ),
            "boundary_conflicts_resolved": False,
        })

    return recovered
