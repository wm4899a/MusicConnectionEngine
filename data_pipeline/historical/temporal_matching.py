from data_pipeline.historical.activity import (
    get_documented_career_interval,
)

from data_pipeline.historical.context_repository import (
    evaluate_temporal_overlap,
)


def get_context_temporal_evidence(activity, scope):
    """Identify temporal evidence supporting a historical context."""

    start = scope["start_year"]
    end = scope["end_year"]

    if start is None or end is None:
        return None

    if activity.get("boundary_conflicts"):
        return None

    release_years = sorted({
        year
        for year in activity["plausible_release_years"]
        if start <= year <= end
    })

    career_interval = get_documented_career_interval(
        activity
    )

    career_overlap = None

    if career_interval is not None:

        overlap = evaluate_temporal_overlap(
            career_interval[0],
            career_interval[1],
            start,
            end,
        )

        if overlap["status"] == "overlap":
            career_overlap = overlap

    if not release_years and career_overlap is None:
        return None

    if release_years and career_overlap is not None:
        evidence_type = "release_and_career"

    elif release_years:
        evidence_type = "observed_release"

    else:
        evidence_type = "documented_career_interval"

    return {
        "evidence_type": evidence_type,
        "overlapping_release_years": release_years,
        "documented_career_interval": career_interval,
        "career_overlap": career_overlap,
    }