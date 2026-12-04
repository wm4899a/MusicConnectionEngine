START_PROPERTIES = {
    "work_period_start",
    "inception",
}

END_PROPERTIES = {
    "work_period_end",
    "dissolution",
}


def resolve_boundary(statements, properties):
    """Resolve consistent boundaries without hiding conflicts."""

    intervals = {
        (statement["start_year"], statement["end_year"])
        for statement in statements
        if statement["property_name"] in properties
    }

    if not intervals:
        return {
            "status": "missing",
            "interval": None,
        }

    if len(intervals) > 1:
        return {
            "status": "conflicting",
            "interval": None,
        }

    start, end = next(iter(intervals))

    return {
        "status": "resolved",
        "interval": (start, end),
    }


def get_career_boundaries(profile):
    """Resolve documented career and lifespan boundaries."""

    activity = profile["activity_boundaries"]
    lifespan = profile["lifespan_boundaries"]

    return {
        "career_start": resolve_boundary(
            activity, START_PROPERTIES
        ),

        "career_end": resolve_boundary(
            activity, END_PROPERTIES
        ),

        "birth": resolve_boundary(
            lifespan, {"birth_date"}
        ),

        "death": resolve_boundary(
            lifespan, {"death_date"}
        ),
    }

def find_boundary_conflicts(boundaries):
    """Identify contradictions between resolved boundaries."""

    conflicts = []

    start = boundaries["career_start"]["interval"]
    end = boundaries["career_end"]["interval"]
    birth = boundaries["birth"]["interval"]
    death = boundaries["death"]["interval"]

    if start and end and start[0] > end[1]:
        conflicts.append("reversed_career")

    if birth and death and birth[0] > death[1]:
        conflicts.append("reversed_lifespan")

    if birth and start and start[1] < birth[0]:
        conflicts.append("career_before_birth")

    if birth and end and end[1] < birth[0]:
        conflicts.append("career_end_before_birth")

    if death and start and start[0] > death[1]:
        conflicts.append("career_start_after_death")

    if death and end and end[0] > death[1]:
        conflicts.append("career_end_after_death")

    return conflicts

def classify_release_year(year, boundaries):
    """Determine whether a release is plausible activity evidence."""
    if find_boundary_conflicts(boundaries):
        return "inconsistent_boundaries"

    birth = boundaries["birth"]["interval"]
    death = boundaries["death"]["interval"]

    career_start = boundaries["career_start"]["interval"]
    career_end = boundaries["career_end"]["interval"]

    if death is not None and year > death[1]:
        return "posthumous"

    if birth is not None and year < birth[0]:
        return "before_birth"

    if career_start is not None and year < career_start[0]:
        return "before_documented_career"

    if career_end is not None and year > career_end[1]:
        return "after_documented_career"

    if any(
        boundary["status"] == "conflicting"
        for boundary in boundaries.values()
    ):
        return "uncertain_boundaries"

    if any(
        boundary["interval"] is not None
        and boundary["interval"][0] != boundary["interval"][1]
        and boundary["interval"][0]
            <= year <= boundary["interval"][1]
        for boundary in boundaries.values()
    ):
        return "uncertain_boundary_year"

    return "plausible_release"


def infer_artist_activity(
    profile,
    *,
    recover_conflicts=False,
):
    """Separate career evidence from discographical chronology."""

    boundaries = get_career_boundaries(profile)

    classified = []

    for album in profile.get("album_chronology", []):

        status = classify_release_year(
            album["release_year"],
            boundaries,
        )

        classified.append({
            **album,
            "activity_status": status,
        })

    plausible_years = sorted({
        album["release_year"]
        for album in classified
        if album["activity_status"] == "plausible_release"
    })

    excluded_years = sorted({
        album["release_year"]
        for album in classified
        if album["activity_status"] != "plausible_release"
    })

    result = {
        "artist_id": profile["artist_id"],
        "boundaries": boundaries,
        "boundary_conflicts": find_boundary_conflicts(
            boundaries
        ),
        "classified_releases": classified,
        "plausible_release_years": plausible_years,
        "excluded_release_years": excluded_years,
    }

    if not recover_conflicts:
        return result

    # Local import avoids a circular module dependency.
    from data_pipeline.historical.temporal_recovery import (
        recover_uncertain_releases,
    )

    recovered = recover_uncertain_releases(
        profile,
        activity=result,
    )

    recovered_index = {
        (row["album_id"], row["release_year"]): row
        for row in recovered
    }

    classified = [
        recovered_index.get(
            (row["album_id"], row["release_year"]),
            row,
        )
        if row["activity_status"] == "uncertain_boundaries"
        else row
        for row in classified
    ]

    return {
        **result,
        "classified_releases": classified,
        "plausible_release_years": sorted({
            row["release_year"]
            for row in classified
            if row["activity_status"] == "plausible_release"
        }),
        "excluded_release_years": sorted({
            row["release_year"]
            for row in classified
            if row["activity_status"] != "plausible_release"
        }),
        "recovered_release_count": len(recovered),
    }

def get_documented_career_interval(activity):
    """Return a conservative interval from documented career boundaries."""

    boundaries = activity["boundaries"]

    if find_boundary_conflicts(boundaries):
        return None

    start = boundaries["career_start"]["interval"]
    end = boundaries["career_end"]["interval"]

    if start is None or end is None:
        return None

    if any(
        boundary["status"] == "conflicting"
        for boundary in boundaries.values()
    ):
        return None

    # Use conservative endpoints when dates are imprecise.
    start_year = start[1]
    end_year = end[0]

    birth = boundaries["birth"]["interval"]
    death = boundaries["death"]["interval"]

    if birth is not None:
        start_year = max(start_year, birth[1])

    if death is not None:
        end_year = min(end_year, death[0])

    if start_year > end_year:
        return None

    return start_year, end_year
