import time
import requests
import re

_WIKIDATA_ID = re.compile(r"Q[1-9][0-9]*\Z")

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
MAX_RETRIES = 4
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def execute_sparql_query(query):
    """Execute a SPARQL request with bounded exponential backoff."""

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = requests.get(
                SPARQL_ENDPOINT,
                params={"query": query, "format": "json"},
                headers=HEADERS,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()
            return response.json()["results"]["bindings"]

        except requests.exceptions.RequestException as error:
            retryable = isinstance(
                error,
                (
                    requests.exceptions.Timeout,
                    requests.exceptions.ConnectionError,
                ),
            ) or (
                error.response is not None
                and error.response.status_code
                in RETRYABLE_STATUS_CODES
            )

            if not retryable or attempt == MAX_RETRIES:
                raise

            delay = 2 ** (attempt + 1)

            if error.response is not None:
                retry_after = error.response.headers.get("Retry-After")

                if retry_after and str(retry_after).isdigit():
                    delay = max(delay, int(retry_after))

            print(
                f"Temporary Wikidata error. "
                f"Retrying in {delay}s "
                f"({attempt + 1}/{MAX_RETRIES})...",
                flush=True,
            )

            time.sleep(delay)


def build_genre_identity_query(musicbrainz_ids):
    """Build a lightweight SPARQL query matching MusicBrainz genre IDs."""

    values = " ".join(
        f'"{musicbrainz_id}"'
        for musicbrainz_id in musicbrainz_ids
    )

    return f"""
    SELECT ?genre ?mbid WHERE {{
        VALUES ?mbid {{ {values} }}

        ?genre wdt:P8052 ?mbid.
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

        bindings = execute_sparql_query(query)

        for row in bindings:
            musicbrainz_id = row["mbid"]["value"]

            match = {
                "wikidata_id": (
                    row["genre"]["value"].split("/")[-1]
                ),
                "label": row.get("genreLabel", {}).get("value"),
            }

            results.setdefault(
                musicbrainz_id, []
            ).append(match)

        if index + batch_size < len(identifiers):
            time.sleep(REQUEST_DELAY)

    return results

def build_genre_relationship_query(wikidata_ids):
    """Build a SPARQL query for candidate genre relationships."""

    values = " ".join(
        f"wd:{wikidata_id}"
        for wikidata_id in wikidata_ids
    )

    return f"""
    SELECT ?genre ?relationship ?relatedGenre ?relatedGenreLabel WHERE {{
        VALUES ?genre {{ {values} }}

        VALUES ?relationship {{
            wdt:P279
            wdt:P361
            wdt:P737
        }}

        ?genre ?relationship ?relatedGenre.

        SERVICE wikibase:label {{
            bd:serviceParam wikibase:language "en".
        }}
    }}
    """



def build_genre_enrichment_query(wikidata_ids):
    """Retrieve direct taxonomy/influence statements plus target genre MBIDs.

    P279 is a subclass candidate; P737 is an influence candidate.
    P361 (part of) is deliberately excluded, as it is not a genre hierarchy.
    """
    ids = list(dict.fromkeys(str(item).strip() for item in wikidata_ids))
    if not ids or any(not _WIKIDATA_ID.fullmatch(item) for item in ids):
        raise ValueError("Expected nonempty valid Wikidata Q identifiers")
    values = " ".join(f"wd:{item}" for item in ids)
    return f"""
    SELECT ?genre ?relationship ?relatedGenre ?relatedGenreLabel ?relatedMbid WHERE {{
      VALUES ?genre {{ {values} }}
      VALUES ?relationship {{ wdt:P279 wdt:P737 }}
      ?genre ?relationship ?relatedGenre.
      FILTER(STRSTARTS(STR(?relatedGenre), "http://www.wikidata.org/entity/Q"))
      OPTIONAL {{ ?relatedGenre wdt:P8052 ?relatedMbid. }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    """


def find_genre_relationships_by_wikidata_ids(wikidata_ids, batch_size=30):
    """Fetch relationship candidates; no database writes or classifications."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    ids = list(dict.fromkeys(str(item).strip() for item in wikidata_ids))
    if not ids:
        return []
    # Validate the entire input before contacting the endpoint.
    build_genre_enrichment_query(ids)
    found = []
    for index in range(0, len(ids), batch_size):
        query = build_genre_enrichment_query(ids[index:index + batch_size])

        for binding in execute_sparql_query(query):
            source = binding["genre"]["value"].rsplit("/", 1)[-1]
            target = binding["relatedGenre"]["value"].rsplit("/", 1)[-1]
            prop = binding["relationship"]["value"].rsplit("/", 1)[-1]
            if (not _WIKIDATA_ID.fullmatch(source) or
                    not _WIKIDATA_ID.fullmatch(target) or
                    prop not in {"P279", "P737"} or source == target):
                continue
            found.append({
                "source_qid": source,
                "target_qid": target,
                "target_label": binding.get("relatedGenreLabel", {}).get("value", ""),
                "target_mbid": binding.get("relatedMbid", {}).get("value", ""),
                "property_id": prop,
            })
        if index + batch_size < len(ids):
            time.sleep(REQUEST_DELAY)
    return found

def build_reverse_subgenre_query(wikidata_ids):
    """Find genres that are direct subclasses of the supplied genres."""
    ids = list(dict.fromkeys(
        str(item).strip() for item in wikidata_ids
    ))

    if not ids or any(
        not _WIKIDATA_ID.fullmatch(item) for item in ids
    ):
        raise ValueError("Expected nonempty valid Wikidata Q identifiers")

    values = " ".join(f"wd:{item}" for item in ids)

    return f"""
    SELECT ?parent ?subgenre ?subgenreMbid WHERE {{
        VALUES ?parent {{ {values} }}

        ?subgenre wdt:P279 ?parent.

        FILTER(STRSTARTS(
            STR(?subgenre),
            "http://www.wikidata.org/entity/Q"
        ))

        OPTIONAL {{
            ?subgenre wdt:P8052 ?subgenreMbid.
        }}
    }}
    """


def find_subgenres_by_wikidata_ids(wikidata_ids, batch_size=5):
    """Discover direct subgenre candidates without modifying the database."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    ids = list(dict.fromkeys(
        str(item).strip() for item in wikidata_ids
    ))

    if not ids:
        return []

    build_reverse_subgenre_query(ids)

    results = []
    seen = set()

    for index in range(0, len(ids), batch_size):
        batch = ids[index:index + batch_size]
        query = build_reverse_subgenre_query(batch)

        response = requests.get(
            SPARQL_ENDPOINT,
            params={"query": query, "format": "json"},
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()

        for row in execute_sparql_query(query):
            parent = row["parent"]["value"].rsplit("/", 1)[-1]
            child = row["subgenre"]["value"].rsplit("/", 1)[-1]

            if (
                not _WIKIDATA_ID.fullmatch(parent)
                or not _WIKIDATA_ID.fullmatch(child)
                or parent == child
            ):
                continue

            mbid = row.get("subgenreMbid", {}).get("value", "")
            key = (child, parent, mbid)

            if key in seen:
                continue

            seen.add(key)

            results.append({
                "source_qid": child,
                "target_qid": parent,
                "source_mbid": mbid,
                "relationship_type": "subgenre_of",
                "source_url": f"https://www.wikidata.org/wiki/{child}",
            })

        if index + batch_size < len(ids):
            time.sleep(REQUEST_DELAY)

    return results
