"""Match individual album releases to historical artist evidence."""

from collections import defaultdict

from data_pipeline.historical.activity import (
    infer_artist_activity,
)

from data_pipeline.historical.evidence import (
    CONTEXTUAL_EVIDENCE_WEIGHTS,
)


def match_album_contexts(
    profile,
    historical_matches,
    *,
    recover_temporal_conflicts=False,
):
    """Require plausible release chronology and same-year evidence."""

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

    releases = defaultdict(list)

    for release in activity["classified_releases"]:

        if release["activity_status"] == "plausible_release":
            releases[release["release_year"]].append(release)

    results = []

    for match in historical_matches:

        if match["artist_id"] != profile["artist_id"]:
            continue

        year = match.get("matched_year")
        level = match.get("evidence_level")

        if year is None:
            continue

        if level not in CONTEXTUAL_EVIDENCE_WEIGHTS:
            continue

        scope = match["scope_evidence"]

        start = scope["start_year"]
        end = scope["end_year"]

        if start is None or end is None:
            continue

        if not start <= year <= end:
            continue

        for release in releases.get(year, []):

            results.append({
                "artist_id": profile["artist_id"],
                "album_id": release["album_id"],
                "release_year": year,
                "context_entity_id": match["context_entity_id"],
                "context_type": match["context_type"],
                "context_label": match["context_label"],
                "scope_id": match["scope_id"],
                "evidence_type": "artist_context_release_overlap",
                "evidence_level": level,
                "chronology_evidence": dict(release),
                "historical_evidence": dict(match),
                "scope_evidence": dict(scope),
                "recording_location_established": False,
                "album_participation_established": False,
                "causal_influence_established": False,
            })

    return results
