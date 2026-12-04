"""Historical context based on documented release editions."""

from data_pipeline.historical.chronology import (
    extract_release_year,
)


def match_release_market_contexts(
    releases,
    country_scopes,
):
    """Match official release editions to historical country scopes."""

    matches = {}

    for release in releases:

        status = str(
            release.get("status") or ""
        ).strip().casefold()

        if status != "official":
            continue

        country = str(
            release.get("country") or ""
        ).strip().upper()

        scopes = country_scopes.get(country, [])

        if not scopes:
            continue

        year = extract_release_year(
            release_date=None,
            release_date_raw=release.get("release_date_raw"),
        )

        if year is None:
            continue

        for scope in scopes:

            if not scope["start_year"] <= year <= scope["end_year"]:
                continue

            identity = (
                release["release_id"],
                scope["context_entity_id"],
                scope["context_type"],
                scope["scope_id"],
                year,
            )

            matches[identity] = {
                "album_id": release["album_id"],
                "release_id": release["release_id"],
                "release_year": year,
                "release_country": country,
                "context_entity_id": scope["context_entity_id"],
                "context_type": scope["context_type"],
                "context_label": scope["context_label"],
                "scope_id": scope["scope_id"],
                "evidence_type": "release_market_overlap",
                "release_evidence": dict(release),
                "scope_evidence": dict(scope),
                "geographical_source": "album_releases.country",
                "chronological_source": "album_releases.release_date_raw",
                "release_market_metadata_supported": True,
                "original_release_established": False,
                "historical_presence_established": False,
                "artist_activity_established": False,
                "recording_location_established": False,
                "participation_established": False,
                "causal_influence_established": False,
            }

    return [
        matches[key]
        for key in sorted(matches)
    ]
