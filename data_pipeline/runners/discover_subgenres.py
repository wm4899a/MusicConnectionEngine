import csv
import time
from pathlib import Path

import requests

from database.connection import get_connection
from data_pipeline.clients.wikidata_sparql_client import (
    find_subgenres_by_wikidata_ids,
    HEADERS,
)

PARENTS = {
    "electronic": "Q9778",
    "funk": "Q164444",
    "hip hop": "Q11401",
    "jazz": "Q8341",
    "rock": "Q11399",
    "soul": "Q131272",
}

OUTPUT = Path(
    "data_pipeline/data/genres/reverse_subgenre_candidates.csv"
)


def get_existing_genres():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name, musicbrainz_id FROM genres"
            )
            return cur.fetchall()


def get_wikidata_labels(qids):
    """Retrieve Wikidata labels with caching and rate-limit handling."""
    import json
    from email.utils import parsedate_to_datetime
    from datetime import datetime, timezone

    cache_path = Path(
        "data_pipeline/data/genres/wikidata_label_cache.json"
    )

    if cache_path.exists():
        with cache_path.open() as file:
            labels = json.load(file)
    else:
        labels = {}

    remaining = list(dict.fromkeys(
        qid for qid in qids if qid not in labels
    ))

    print(f"Labels cached: {len(qids) - len(remaining)}")
    print(f"Labels to retrieve: {len(remaining)}")

    batch_size = 25

    with requests.Session() as session:
        for index in range(0, len(remaining), batch_size):
            batch = remaining[index:index + batch_size]

            for attempt in range(5):
                try:
                    response = session.get(
                        "https://www.wikidata.org/w/api.php",
                        params={
                            "action": "wbgetentities",
                            "ids": "|".join(batch),
                            "props": "labels",
                            "languages": "en",
                            "format": "json",
                        },
                        headers=HEADERS,
                        timeout=30,
                    )

                    if response.status_code in (429, 500, 502, 503, 504):
                        if attempt == 4:
                            response.raise_for_status()

                        retry_after = response.headers.get("Retry-After")
                        delay = min(60, 2 ** (attempt + 2))

                        if retry_after:
                            try:
                                delay = min(120, max(0, float(retry_after)))
                            except ValueError:
                                try:
                                    retry_date = parsedate_to_datetime(retry_after)
                                    delay = min(
                                        120,
                                        max(
                                            0,
                                            (retry_date - datetime.now(timezone.utc))
                                            .total_seconds()
                                        ),
                                    )
                                except (TypeError, ValueError, OverflowError):
                                    pass

                        print(f"API busy. Retrying after {delay:.0f}s...")
                        time.sleep(delay)
                        continue

                    response.raise_for_status()

                    for qid, entity in response.json()["entities"].items():
                        labels[qid] = (
                            entity.get("labels", {})
                            .get("en", {})
                            .get("value", "")
                        )

                    cache_path.parent.mkdir(parents=True, exist_ok=True)

                    with cache_path.open("w") as file:
                        json.dump(labels, file, indent=2)

                    print(
                        f"Processed {min(index + batch_size, len(remaining))}"
                        f"/{len(remaining)} uncached entities"
                    )
                    break

                except requests.exceptions.RequestException:
                    if attempt == 4:
                        raise
                    delay = min(60, 2 ** (attempt + 2))
                    print(f"Request failed. Retrying after {delay}s...")
                    time.sleep(delay)

            if index + batch_size < len(remaining):
                time.sleep(2)

    return labels


def discover():
    existing = get_existing_genres()

    by_name = {
        name.lower(): name for name, _ in existing
    }
    by_mbid = {
        str(mbid): name
        for name, mbid in existing
        if mbid
    }

    discovered = []

    for parent_name, parent_qid in PARENTS.items():
        print(f"Discovering subgenres of {parent_name}...")

        results = find_subgenres_by_wikidata_ids(
            [parent_qid],
            batch_size=1,
        )

        for result in results:
            discovered.append({
                **result,
                "parent_name": parent_name,
            })

        print(f"  Found {len(results)} candidates")

    qids = list(dict.fromkeys(
        row["source_qid"] for row in discovered
    ))

    print(f"Resolving labels for {len(qids)} unique entities...")
    labels = get_wikidata_labels(qids)

    rows = []
    seen = set()

    for item in discovered:
        qid = item["source_qid"]
        mbid = item["source_mbid"]
        name = labels.get(qid, "").strip().lower()
        parent = item["parent_name"]

        key = (qid, parent)
        if key in seen:
            continue

        seen.add(key)

        if mbid and mbid in by_mbid:
            status = "existing_genre"
        elif name and name in by_name:
            status = "needs_identity_review"
        elif mbid and name:
            status = "new_genre"
        else:
            status = "needs_identity_review"

        rows.append({
            "approved": "",
            "status": status,
            "source_name": name,
            "source_mbid": mbid,
            "source_qid": qid,
            "relationship_type": "subgenre_of",
            "target_name": parent,
            "target_qid": PARENTS[parent],
            "source_url": item["source_url"],
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    fields = [
        "approved",
        "status",
        "source_name",
        "source_mbid",
        "source_qid",
        "relationship_type",
        "target_name",
        "target_qid",
        "source_url",
    ]

    with OUTPUT.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nWrote {len(rows)} candidate relationships")
    print(f"Output: {OUTPUT}")

    from collections import Counter
    print("Statuses:", dict(Counter(
        row["status"] for row in rows
    )))
    print("No database writes performed.")


if __name__ == "__main__":
    discover()
