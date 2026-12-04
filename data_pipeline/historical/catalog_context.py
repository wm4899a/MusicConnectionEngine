"""Album-specific historical context from catalog geography."""

from collections import defaultdict

from data_pipeline.historical.activity import infer_artist_activity


# Explicitly reviewed country identities.
# Never infer national identity from a subnational scope.
COUNTRY_IDENTITIES = {
    "Q30": "US",
    "Q114": "KE",
    "Q423": "KP",
    "Q148": "CN",
    "Q822": "LB",
    "Q241": "CU",
    "Q884": "KR",
    "Q928": "PH",
    "Q29": "ES",
    "Q43": "TR",
    "Q115": "ET",
    "Q881": "VN",
    "Q155": "BR",
    "Q298": "CL",
    "Q414": "AR",
    "Q262": "DZ",
    "Q252": "ID",
    "Q1033": "NG",
    "Q45": "PT",
    "Q794": "IR",
    "Q258": "ZA",
    "Q766": "JM",
    "Q902": "BD",
    "Q664": "NZ",
}

ELIGIBLE_CONTEXT_TYPES = {
    "historical_period",
    "historical_event",
    "historical_process",
}


def index_country_scopes(scopes):
    """Index approved country-level historical scopes."""

    index = defaultdict(list)

    for scope in scopes:

        if scope["context_type"] not in ELIGIBLE_CONTEXT_TYPES:
            continue

        if scope["scope_type"] != "affected_region":
            continue

        country = COUNTRY_IDENTITIES.get(
            scope["geographical_wikidata_id"]
        )

        if country is None:
            continue

        start = scope["start_year"]
        end = scope["end_year"]

        if start is None or end is None or start > end:
            continue

        index[country].append(scope)

    return dict(index)


def match_catalog_album_contexts(
    profile,
    artist_country,
    country_scopes,
    *,
    recover_temporal_conflicts=False,
):
    """Match plausible album chronology to catalog-country contexts.

    Catalog country is not proof of historical residence,
    recording location, or release market.
    """

    country = str(artist_country or "").strip().upper()

    scopes = country_scopes.get(country, [])

    if not scopes:
        return []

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

    matches = {}

    for release in activity["classified_releases"]:

        if release["activity_status"] != "plausible_release":
            continue

        year = release["release_year"]

        for scope in scopes:

            if not scope["start_year"] <= year <= scope["end_year"]:
                continue

            identity = (
                release["album_id"],
                scope["context_entity_id"],
                scope["context_type"],
                scope["scope_id"],
                year,
            )

            matches[identity] = {
                "artist_id": profile["artist_id"],
                "album_id": release["album_id"],
                "release_year": year,
                "catalog_country": country,
                "context_entity_id": scope["context_entity_id"],
                "context_type": scope["context_type"],
                "context_label": scope["context_label"],
                "scope_id": scope["scope_id"],
                "evidence_type": "catalog_country_release_overlap",
                "evidence_level": "contextual",
                "geographical_source": "artists.country",
                "chronology_evidence": dict(release),
                "scope_evidence": dict(scope),
                "historical_presence_established": False,
                "recording_location_established": False,
                "release_market_established": False,
                "participation_established": False,
                "causal_influence_established": False,
            }

    return [
        matches[key]
        for key in sorted(matches)
    ]
