import time

import requests


SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"

HEADERS = {
    "User-Agent": (
        "MusicConnectionEngine/0.1 "
        "(academic research project)"
    ),
    "Accept": "application/sparql-results+json",
}

REQUEST_TIMEOUT = 60
DEFAULT_BATCH_SIZE = 50
REQUEST_DELAY = 1.0


def build_genre_identity_query(musicbrainz_ids):
    """Build a SPARQL query matching MusicBrainz genre IDs."""

    values = " ".join(
        f'"{musicbrainz_id}"'
        for musicbrainz_id in musicbrainz_ids
    )

    return f"""
    SELECT ?genre ?genreLabel ?mbid WHERE {{
        VALUES ?mbid {{ {values} }}

        ?genre wdt:P8052 ?mbid.

        SERVICE wikibase:label {{
            bd:serviceParam wikibase:language "en".
        }}
    }}
    """


def find_genres_by_musicbrainz_ids(
    musicbrainz_ids,
    batch_size=DEFAULT_BATCH_SIZE
):
    """
    Resolve MusicBrainz genre IDs to Wikidata entities.

    Returns a dictionary keyed by MusicBrainz UUID.
    Each UUID maps to a list of matching Wikidata entities.
    """

    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    identifiers = list(dict.fromkeys(
        str(identifier).strip()
        for identifier in musicbrainz_ids
        if identifier and str(identifier).strip()
    ))

    results = {}

    for index in range(0, len(identifiers), batch_size):
        batch = identifiers[index:index + batch_size]

        query = build_genre_identity_query(batch)

        response = requests.get(
            SPARQL_ENDPOINT,
            params={
                "query": query,
                "format": "json",
            },
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        bindings = response.json()["results"]["bindings"]

        for row in bindings:
            musicbrainz_id = row["mbid"]["value"]

            match = {
                "wikidata_id": (
                    row["genre"]["value"].split("/")[-1]
                ),
                "label": row["genreLabel"]["value"],
            }

            results.setdefault(
                musicbrainz_id, []
            ).append(match)

        if index + batch_size < len(identifiers):
            time.sleep(REQUEST_DELAY)

    return results