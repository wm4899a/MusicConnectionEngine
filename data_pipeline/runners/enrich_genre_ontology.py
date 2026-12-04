"""Discover Wikidata genre links into CSV; separately apply approved rows.

Run from repository root:
  python -m data_pipeline.runners.enrich_genre_ontology discover
  # inspect/edit data_pipeline/data/genres/wikidata_relationship_candidates.csv
  python -m data_pipeline.runners.enrich_genre_ontology apply

Only rows explicitly marked approved=yes are applied.
"""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
from uuid import UUID
import json
import time

from database.connection import get_connection
from data_pipeline.clients.wikidata_sparql_client import (
    find_genres_by_musicbrainz_ids,
    find_genre_relationships_by_wikidata_ids,
)
from data_pipeline.genres.import_genres import load_genre, normalize_genre_name
from data_pipeline.genres.import_genre_relationships import insert_genre_relationship

DEFAULT_CSV = Path("data_pipeline/data/genres/wikidata_relationship_candidates.csv")
DEFAULT_CHECKPOINT = Path(
    "data_pipeline/data/genres/relationship_discovery_checkpoint.json"
)
COLUMNS = [
    "approved", "status", "source_name", "source_mbid", "source_qid",
    "relationship_type", "target_name", "target_mbid", "target_qid",
    "source_url",
]
PROPERTY_TYPES = {"P279": "subgenre_of", "P737": "influenced_by"}


def canonical_uuid(value):
    if not value:
        return ""
    try:
        return str(UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return ""


def read_genres():
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT name, musicbrainz_id FROM genres ORDER BY name")
        return [(name, canonical_uuid(mbid)) for name, mbid in cur.fetchall()]


def build_candidates(existing_genres, matches, relationships):
    """Pure conversion; never trust name equality as an identity match."""
    existing_by_mbid = {mbid: name for name, mbid in existing_genres if mbid}
    source_by_qid = defaultdict(set)
    for mbid, linked in matches.items():
        mbid = canonical_uuid(mbid)
        if mbid not in existing_by_mbid:
            continue
        for item in linked:
            source_by_qid[item["wikidata_id"]].add(mbid)

    grouped = defaultdict(list)
    for relationship in relationships:
        key = (relationship["source_qid"], relationship["target_qid"],
               relationship["property_id"])
        grouped[key].append(relationship)

    candidates = []
    for (source_qid, target_qid, prop), items in sorted(grouped.items()):
        sources = source_by_qid.get(source_qid, set())
        if len(sources) != 1 or prop not in PROPERTY_TYPES:
            continue
        source_mbid = next(iter(sources))
        source_name = existing_by_mbid[source_mbid]
        target_mbids = {canonical_uuid(item.get("target_mbid")) for item in items}
        target_mbids.discard("")
        # A target may already have been independently resolved via P8052.
        linked_targets = source_by_qid.get(target_qid, set())
        combined = target_mbids | linked_targets
        label = normalize_genre_name(items[0].get("target_label")) or ""
        if len(combined) > 1:
            status, target_mbid = "ambiguous_identity", ""
        elif len(combined) == 1:
            target_mbid = next(iter(combined))
            status = "existing_genre" if target_mbid in existing_by_mbid else "new_genre"
        else:
            status, target_mbid = "needs_identity_review", ""
        target_name = existing_by_mbid.get(target_mbid, label)
        if target_mbid == source_mbid or not target_name:
            continue
        candidates.append({
            "approved": "", "status": status,
            "source_name": source_name, "source_mbid": source_mbid,
            "source_qid": source_qid,
            "relationship_type": PROPERTY_TYPES[prop],
            "target_name": target_name, "target_mbid": target_mbid,
            "target_qid": target_qid,
            "source_url": f"https://www.wikidata.org/wiki/{source_qid}",
        })
    return candidates

def load_checkpoint(path):
    """Load previously completed discovery progress."""

    if not path.exists():
        return {
            "completed_ids": [],
            "relationships": [],
        }

    with path.open(encoding="utf-8") as file:
        return json.load(file)


def save_checkpoint(path, checkpoint):
    """Atomically save discovery progress."""

    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = path.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(
            checkpoint,
            file,
            ensure_ascii=False,
            indent=2,
        )

    temporary_path.replace(path)

def discover_relationships_resumable(
    wikidata_ids,
    checkpoint_path=DEFAULT_CHECKPOINT,
    batch_size=25,
):
    """Discover relationships while preserving completed batches."""

    if batch_size < 1:
        raise ValueError("batch_size must be positive")

    checkpoint = load_checkpoint(checkpoint_path)
    completed = set(checkpoint["completed_ids"])

    identifiers = list(dict.fromkeys(wikidata_ids))

    pending = [
        qid for qid in identifiers
        if qid not in completed
    ]

    print(f"Total genres: {len(identifiers)}")
    print(f"Already completed: {len(completed.intersection(identifiers))}")
    print(f"Remaining: {len(pending)}")

    for index in range(0, len(pending), batch_size):
        batch = pending[index:index + batch_size]

        relationships = find_genre_relationships_by_wikidata_ids(
            batch,
            batch_size=batch_size,
        )

        checkpoint["relationships"].extend(relationships)
        completed.update(batch)
        checkpoint["completed_ids"] = sorted(completed)

        save_checkpoint(checkpoint_path, checkpoint)

        print(
            f"Completed: "
            f"{len(completed.intersection(identifiers))}/{len(identifiers)}",
            flush=True,
        )

        if index + batch_size < len(pending):
            time.sleep(1)

    requested = set(identifiers)

    return [
        row for row in checkpoint["relationships"]
        if row["source_qid"] in requested
    ]

def read_verified_genre_identities():
    """Retrieve stored MusicBrainz-to-Wikidata mappings."""

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT
                g.musicbrainz_id,
                e.external_id
            FROM genres g
            JOIN genre_external_ids e
                ON g.genre_id = e.genre_id
            WHERE e.source = 'wikidata'
              AND g.musicbrainz_id IS NOT NULL
            ORDER BY g.name
        """)

        matches = defaultdict(list)

        for mbid, qid in cur.fetchall():
            matches[canonical_uuid(mbid)].append({
                "wikidata_id": qid,
                "label": None,
            })

    return dict(matches)

def discover(csv_path, batch_size=30, limit=None, offset=0):
    genres = read_genres()
    ids = [mbid for _, mbid in genres if mbid]
    ids = ids[offset:]

    if limit is not None:
        ids = ids[:limit]
    stored_matches = read_verified_genre_identities()

    matches = {
        mbid: stored_matches[mbid]
        for mbid in ids
        if mbid in stored_matches
    }

    qids = sorted({
        item["wikidata_id"]
        for found in matches.values()
        for item in found
    })

    print(f"Using {len(matches)} stored genre identity mappings")
    print(f"Resolved {len(matches)} MusicBrainz IDs to {len(qids)} Wikidata entities")
    relationships = discover_relationships_resumable(
        qids,
        checkpoint_path=DEFAULT_CHECKPOINT,
        batch_size=batch_size,
    )
    candidates = build_candidates(genres, matches, relationships)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(candidates)
    print(f"Wrote {len(candidates)} candidate relationships to {csv_path}")
    print("Statuses:", dict(Counter(row["status"] for row in candidates)))
    print("No database writes were performed. Review the CSV and mark approved=yes.")


def apply(csv_path):
    if not csv_path.is_file():
        raise FileNotFoundError(f"Candidate CSV missing: {csv_path}")
    with csv_path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    approved = [row for row in rows if row.get("approved", "").strip().lower() == "yes"]
    if not approved:
        print("No approved=yes rows. Nothing to import.")
        return

    # Apply per-row, with the existing insertion functions enforcing conflicts.
    # Crucially: never auto-create a genre without a verified MusicBrainz UUID.
    stats = Counter()
    for row in approved:
        try:
            source_mbid = canonical_uuid(row.get("source_mbid"))
            target_mbid = canonical_uuid(row.get("target_mbid"))
            if not source_mbid or not target_mbid:
                raise ValueError("Both genres require verified MusicBrainz IDs")
            if row["status"] not in {"existing_genre", "new_genre"}:
                raise ValueError("Identity review required")
            if row["relationship_type"] not in PROPERTY_TYPES.values():
                raise ValueError("Unsupported relationship type")
            source_qid = row["source_qid"]
            if row["source_url"] != f"https://www.wikidata.org/wiki/{source_qid}":
                raise ValueError("Invalid provenance URL")
            with get_connection() as conn, conn.cursor() as cur:
                cur.execute("SELECT name FROM genres WHERE musicbrainz_id = %s", (source_mbid,))
                source_result = cur.fetchone()
                cur.execute("SELECT name FROM genres WHERE musicbrainz_id = %s", (target_mbid,))
                target_result = cur.fetchone()
            if not source_result or source_result[0] != row["source_name"]:
                raise ValueError("Source identifier/name no longer match database")
            if target_result:
                if target_result[0] != row["target_name"]:
                    raise ValueError("Target identifier/name no longer match database")
                target_name = target_result[0]
            elif row["status"] == "new_genre":
                target_name = normalize_genre_name(row["target_name"])
                if not target_name:
                    raise ValueError("Missing new genre name")
                load_genre({"name": target_name, "musicbrainz_id": target_mbid})
                stats["new_genres_added"] += 1
            else:
                raise ValueError("Target genre not found; review required")
            result = insert_genre_relationship(
                source_genre=source_result[0],
                target_genre=target_name,
                relationship_type=row["relationship_type"],
                source_name="Wikidata",
                source_url=row["source_url"],
            )
            stats[result["status"]] += 1
        except (ValueError, KeyError, TypeError) as error:
            stats["skipped"] += 1
            print(f"SKIPPED {row.get('source_name')} -> {row.get('target_name')}: {error}")
    print("Import summary:", dict(stats))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["discover", "apply"])
    parser.add_argument("--file", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--batch-size", type=int, default=30)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of genres to process",
    )
    parser.add_argument(
        "--offset",
        type=int,
        default=0,
        help="Skip the first N genre identifiers",
    )
    args = parser.parse_args()
    if (
            args.batch_size < 1
            or (args.limit is not None and args.limit < 1)
            or args.offset < 0
    ):
        parser.error("--batch-size and --limit must be positive; --offset cannot be negative")
    if args.mode == "discover":
        discover(
            args.file,
            args.batch_size,
            args.limit,
            args.offset,
        )
    else:
        apply(args.file)


if __name__ == "__main__":
    main()
