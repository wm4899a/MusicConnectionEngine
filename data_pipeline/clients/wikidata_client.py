import requests
import time
import re

BASE_URL = "https://www.wikidata.org/w/api.php"

HEADERS = {
    "User-Agent": "MusicConnectionEngine/0.1 (contact: wpeytonbell@gmail.com)"
}

def search_entity(name):
    params = {
        "action": "wbsearchentities",
        "search": name,
        "language": "en",
        "format": "json",
        "limit": 5
    }

    response = requests.get(
        BASE_URL,
        headers=HEADERS,
        params=params,
        timeout=15
    )

    response.raise_for_status()
    return response.json()

def get_entity_details(entity_id):
    params = {
        "action": "wbgetentities",
        "ids": entity_id,
        "props": "labels|descriptions|claims",
        "languages": "en",
        "format": "json"
    }

    response = requests.get(
        BASE_URL,
        headers=HEADERS,
        params=params,
        timeout=15
    )

    response.raise_for_status()
    return response.json()

def get_entities_batch(entity_ids, max_retries=4):
    """Retrieve full Wikidata metadata for up to 50 entities."""

    entity_ids = list(dict.fromkeys(entity_ids))

    if not entity_ids:
        return {"entities": {}}

    if len(entity_ids) > 50:
        raise ValueError("Maximum batch size is 50 entities.")

    if max_retries < 0:
        raise ValueError("Retry count cannot be negative.")

    if any(
        not isinstance(qid, str)
        or not re.fullmatch(r"Q[1-9][0-9]*", qid)
        for qid in entity_ids
    ):
        raise ValueError("Invalid Wikidata entity identifier.")

    params = {
        "action": "wbgetentities",
        "ids": "|".join(entity_ids),
        "props": "labels|descriptions|claims",
        "format": "json",
        "maxlag": 5,
    }

    retryable_statuses = {
        429, 500, 502, 503, 504
    }

    for attempt in range(max_retries + 1):

        delay = min(2 ** attempt, 60)

        try:
            response = requests.get(
                BASE_URL,
                headers=HEADERS,
                params=params,
                timeout=60,
            )

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
        ):
            if attempt == max_retries:
                raise

            time.sleep(delay)
            continue

        if response.status_code in retryable_statuses:

            if attempt == max_retries:
                response.raise_for_status()

            retry_after = response.headers.get(
                "Retry-After", ""
            )

            if retry_after.isdigit():
                delay = max(delay, int(retry_after))

            time.sleep(delay)
            continue

        response.raise_for_status()

        data = response.json()

        error = data.get("error")

        if error:

            if (
                error.get("code") in {
                    "maxlag",
                    "ratelimited",
                }
                and attempt < max_retries
            ):
                time.sleep(delay)
                continue

            raise RuntimeError(
                f"Wikidata API error: {error}"
            )

        if not isinstance(data.get("entities"), dict):
            raise ValueError(
                "Invalid Wikidata entity response."
            )

        return data

    raise RuntimeError("Wikidata batch retrieval failed.")

def get_entity_labels(entity_ids):
    params = {
        "action": "wbgetentities",
        "ids": "|".join(entity_ids),
        "props": "labels",
        "format": "json",
    }

    response = requests.get(
        BASE_URL,
        headers=HEADERS,
        params=params,
        timeout=15,
    )

    response.raise_for_status()
    data = response.json()

    labels = {}

    for entity_id, entity in data.get("entities", {}).items():
        entity_labels = entity.get("labels", {})

        preferred_languages = ("en", "mul", "fr")

        label = next(
            (
                entity_labels[language]["value"]
                for language in preferred_languages
                if entity_labels.get(language, {}).get("value")
            ),
            None,
        )

        if label is None:
            label = next(
                (
                    details["value"]
                    for details in entity_labels.values()
                    if details.get("value")
                ),
                "Unknown",
            )

        labels[entity_id] = label

    return labels


def find_artist_by_musicbrainz_id(musicbrainz_id):
    params = {
        "action": "query",
        "list": "search",
        "srsearch": f'haswbstatement:P434={musicbrainz_id}',
        "srnamespace": 0,
        "format": "json"
    }

    response = requests.get(
        BASE_URL,
        headers=HEADERS,
        params=params,
        timeout=15
    )

    response.raise_for_status()
    data = response.json()

    results = data.get("query", {}).get("search", [])

    if results:
        return results[0]["title"]

    return None

def verify_musicbrainz_match(wikidata_id, musicbrainz_id):
    data = get_entity_details(wikidata_id)

    entity = data.get("entities", {}).get(wikidata_id, {})
    claims = entity.get("claims", {})

    for claim in claims.get("P434", []):
        value = (
            claim.get("mainsnak", {})
            .get("datavalue", {})
            .get("value")
        )

        if str(value) == str(musicbrainz_id):
            return True

    return False

# --------------------------------------------------
# HISTORICAL AND MUSICAL ENRICHMENT
# --------------------------------------------------

HISTORICAL_PROPERTIES = {
    "birthplace": "P19",
    "deathplace": "P20",
    "residence": "P551",
    "occupation": "P106",
    "genre": "P136",
    "instrument": "P1303",
    "citizenship": "P27",
    "influenced_by": "P737",
}


def extract_entity_ids(entity, property_id):
    """
    Extract linked Wikidata entity identifiers
    from an artist's claims.
    """
    values = []

    claims = entity.get("claims", {}).get(property_id, [])

    for claim in claims:
        if claim.get("rank") == "deprecated":
            continue

        snak = claim.get("mainsnak", {})

        if snak.get("snaktype") != "value":
            continue

        value = snak.get("datavalue", {}).get("value", {})

        if isinstance(value, dict) and "id" in value:
            values.append(value["id"])

    return list(dict.fromkeys(values))


def get_artist_historical_data(wikidata_id):
    """
    Retrieve selected historical and musical
    properties for an artist.
    """
    data = get_entity_details(wikidata_id)

    entity = data.get("entities", {}).get(wikidata_id)

    if not entity or entity.get("missing"):
        raise ValueError(f"Wikidata entity not found: {wikidata_id}")

    properties = {
        property_name: extract_entity_ids(entity, property_id)
        for property_name, property_id in HISTORICAL_PROPERTIES.items()
    }

    linked_ids = list(dict.fromkeys(
        entity_id
        for values in properties.values()
        for entity_id in values
    ))

    labels = {}

    # Resolve identifiers to names in manageable batches.
    for index in range(0, len(linked_ids), 50):
        batch = linked_ids[index:index + 50]

        if batch:
            labels.update(get_entity_labels(batch))
            time.sleep(0.2)

    return {
        "wikidata_id": wikidata_id,
        "name": (
            entity.get("labels", {})
            .get("en", {})
            .get("value", "Unknown")
        ),
        "description": (
            entity.get("descriptions", {})
            .get("en", {})
            .get("value", "")
        ),
        "properties": {
            property_name: [
                {
                    "wikidata_id": entity_id,
                    "name": labels.get(entity_id, entity_id)
                }
                for entity_id in entity_ids
            ]
            for property_name, entity_ids in properties.items()
        }
    }

if __name__ == "__main__":
    entity_ids = [
        "Q49229",
        "Q30",
        "Q177220",
        "Q488205",
        "Q36834",
        "Q753110",
        "Q4610556",
        "Q639669"
    ]

    labels = get_entity_labels(entity_ids)

    for entity_id, label in labels.items():
        print(f"{entity_id}: {label}")
