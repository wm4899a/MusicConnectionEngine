import requests
import time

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

def get_entity_labels(entity_ids):
    params = {
        "action": "wbgetentities",
        "ids": "|".join(entity_ids),
        "props": "labels",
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
    data = response.json()

    labels = {}

    for entity_id, entity in data.get("entities", {}).items():
        labels[entity_id] = (
            entity.get("labels", {})
            .get("en", {})
            .get("value", "Unknown")
        )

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
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")

        if value == musicbrainz_id:
            return True

    return False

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
