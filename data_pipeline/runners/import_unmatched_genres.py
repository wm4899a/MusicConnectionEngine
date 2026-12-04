import argparse
import csv
import uuid
from pathlib import Path

from database.connection import get_connection
from data_pipeline.genres.import_genres import (
    load_genre,
    normalize_genre_name,
)
from data_pipeline.genres.import_genre_external_ids import (
    link_genre_wikidata_id,
)

INPUT_FILE = Path(
    "data_pipeline/data/genres/unmatched_genre_candidates.csv"
)


def prepare_candidates():
    with INPUT_FILE.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    candidates = []
    seen_names = set()
    seen_mbids = set()
    seen_qids = set()

    for row in rows:
        name = normalize_genre_name(row["candidate_name"])
        mbid = row["musicbrainz_id"].strip()
        qid = row["wikidata_id"].strip()

        if not name or not mbid:
            continue

        mbid = str(uuid.UUID(mbid))

        if (
            name in seen_names
            or mbid in seen_mbids
            or qid in seen_qids
        ):
            raise ValueError(f"Duplicate candidate: {name}")

        seen_names.add(name)
        seen_mbids.add(mbid)
        seen_qids.add(qid)

        candidates.append({
            "name": name,
            "musicbrainz_id": mbid,
            "wikidata_id": qid,
        })

    return candidates


def validate_database(candidates):
    """Check existing identities before making changes."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT g.genre_id, g.name, g.musicbrainz_id,
                       e.external_id
                FROM genres g
                LEFT JOIN genre_external_ids e
                  ON e.genre_id = g.genre_id
                 AND e.source = 'wikidata'
            """)

            records = cur.fetchall()

    by_name = {}
    by_mbid = {}
    by_qid = {}

    for genre_id, name, mbid, qid in records:
        by_name[name.casefold()] = (genre_id, mbid, qid)

        if mbid:
            by_mbid[str(mbid)] = (genre_id, name)

        if qid:
            by_qid[qid] = (genre_id, name)

    for candidate in candidates:
        name = candidate["name"]
        mbid = candidate["musicbrainz_id"]
        qid = candidate["wikidata_id"]

        name_match = by_name.get(name)
        mbid_match = by_mbid.get(mbid)
        qid_match = by_qid.get(qid)

        ids = {
            match[0]
            for match in (name_match, mbid_match, qid_match)
            if match
        }

        if len(ids) > 1:
            raise ValueError(f"Conflicting identities: {name}")

        if name_match:
            existing_mbid = name_match[1]
            existing_qid = name_match[2]

            if existing_mbid and str(existing_mbid) != mbid:
                raise ValueError(f"Conflicting MusicBrainz ID: {name}")

            if existing_qid and existing_qid != qid:
                raise ValueError(f"Conflicting Wikidata ID: {name}")

        if mbid_match and mbid_match[1].casefold() != name:
            raise ValueError(f"Conflicting MusicBrainz name: {name}")

        if qid_match and qid_match[1].casefold() != name:
            raise ValueError(f"Conflicting Wikidata name: {name}")


def run(apply=False):
    candidates = prepare_candidates()
    validate_database(candidates)

    print(f"Validated candidates: {len(candidates)}")

    if not apply:
        print("DRY RUN — No database changes")
        return

    imported = 0

    for candidate in candidates:
        name = candidate["name"]
        mbid = candidate["musicbrainz_id"]
        qid = candidate["wikidata_id"]

        load_genre({
            "name": name,
            "musicbrainz_id": mbid,
        })

        link_genre_wikidata_id(
            name,
            qid,
            musicbrainz_id=mbid,
        )

        imported += 1

    print(f"Successfully processed: {imported}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write validated genres and identities to PostgreSQL",
    )
    args = parser.parse_args()

    run(apply=args.apply)