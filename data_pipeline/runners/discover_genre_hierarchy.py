import csv
from pathlib import Path
import time
import requests

from database.connection import get_connection
from data_pipeline.clients.wikidata_sparql_client import (
    find_subgenres_by_wikidata_ids,
)

OUTPUT_FILE = Path(
    "data_pipeline/data/genres/hierarchy_candidates.csv"
)

CHECKPOINT_FILE = Path(
    "data_pipeline/data/genres/hierarchy_completed_parents.txt"
)

def get_verified_parent_genres():
    """Return genres with verified Wikidata identities."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT g.genre_id, g.name, e.external_id
                FROM genres g
                JOIN genre_external_ids e
                    ON e.genre_id = g.genre_id
                WHERE e.source = 'wikidata'
                ORDER BY g.name
            """)

            return [
                {
                    "genre_id": genre_id,
                    "name": name,
                    "wikidata_id": qid,
                }
                for genre_id, name, qid in cur.fetchall()
            ]

def discover_hierarchy(parents, batch_size=3):
    """Discover subgenres and save successful batches to CSV."""
    completed = set()

    if CHECKPOINT_FILE.exists():
        completed = {
            line.strip()
            for line in CHECKPOINT_FILE.read_text().splitlines()
            if line.strip()
        }

    parents = [
        parent for parent in parents
        if parent["wikidata_id"] not in completed
    ]

    print(f"Parents remaining to discover: {len(parents)}")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "approved",
        "source_qid",
        "source_mbid",
        "target_name",
        "target_qid",
        "relationship_type",
        "source_url",
    ]

    existing = set()

    if OUTPUT_FILE.exists():
        with OUTPUT_FILE.open(newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                existing.add(
                    (row["source_qid"], row["target_qid"])
                )

    total_new = 0

    for start in range(0, len(parents), batch_size):
        batch = parents[start:start + batch_size]

        qids = [parent["wikidata_id"] for parent in batch]
        names = {
            parent["wikidata_id"]: parent["name"]
            for parent in batch
        }

        print(
            f"\nBatch {start // batch_size + 1}: "
            f"{', '.join(names.values())}",
            flush=True,
        )

        try:
            results = find_subgenres_by_wikidata_ids(
                qids,
                batch_size=batch_size,
            )
        except requests.exceptions.RequestException as exc:
            print(f"Request failed: {exc}")
            print("Previous results remain saved.")
            continue

        new_rows = []

        for result in results:
            key = (
                result["source_qid"],
                result["target_qid"],
            )

            if key in existing:
                continue

            existing.add(key)

            new_rows.append({
                "approved": "",
                "source_qid": result["source_qid"],
                "source_mbid": result.get("source_mbid", ""),
                "target_name": names[result["target_qid"]],
                "target_qid": result["target_qid"],
                "relationship_type": result["relationship_type"],
                "source_url": result["source_url"],
            })

        write_header = (
            not OUTPUT_FILE.exists()
            or OUTPUT_FILE.stat().st_size == 0
        )

        with OUTPUT_FILE.open(
            "a", newline="", encoding="utf-8"
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=fieldnames,
            )

            if write_header:
                writer.writeheader()

            writer.writerows(new_rows)

        total_new += len(new_rows)

        print(f"Saved {len(new_rows)} new relationships.")

        with CHECKPOINT_FILE.open("a", encoding="utf-8") as file:
            for qid in qids:
                file.write(f"{qid}\n")

        time.sleep(2)

    print(f"\nTotal new relationships saved: {total_new}")

