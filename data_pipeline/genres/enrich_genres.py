import requests
import csv
import time
import os

from database.connection import get_connection
from urllib.parse import unquote, urlparse

WIKIPEDIA_TITLE_OVERRIDES = {
    "soul": "Soul music",
    "electronic": "Electronic music",
    "psychedelic": "Psychedelic music",
    "rock": "Rock music",
    "pop": "Pop music",
    "folk": "Folk music",
    "calypso": "Calypso music",
    "latin": "Latin music",
    "experimental": "Experimental music",
    "ambient pop": "Ambient pop",
    "ambient": "Ambient music",
    "lounge": "Lounge music",
    "electro": "Electro (music)",
}

WIKIPEDIA_SKIP_GENRES = {
    "leftfield",
    "ambient pop",
    "ballad",
}

def get_wikipedia_article_title(genre_name):
    """
    Resolve a genre name to its expected Wikipedia article title.
    """
    normalized = genre_name.strip().lower()

    return WIKIPEDIA_TITLE_OVERRIDES.get(
        normalized,
        genre_name
    )

def get_genres_needing_descriptions(limit=10):
    """
    Retrieve genres that do not yet have descriptions.
    """
    query = """
        SELECT genre_id, name, musicbrainz_id
        FROM genres
        WHERE description IS NULL
           OR TRIM(description) = ''
        ORDER BY genre_id
        LIMIT %s;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (limit,))
            return cur.fetchall()

def fetch_wikipedia_description(article_title):
    """
    Retrieve a Wikipedia article summary and its source URL.
    Does not modify the database.
    """
    url = (
        "https://en.wikipedia.org/api/rest_v1/page/summary/"
        + requests.utils.quote(article_title, safe="")
    )

    response = requests.get(
        url,
        headers={
            "User-Agent": "MusicConnectionEngine/0.1 (academic research project)"
        },
        timeout=15
    )

    response.raise_for_status()
    data = response.json()

    if data.get("type") == "disambiguation":
        return None

    description = data.get("extract")
    source_url = data.get("content_urls", {}).get("desktop", {}).get("page")

    actual_title = unquote(
        urlparse(source_url).path.rsplit("/", 1)[-1]
    ).replace("_", " ") if source_url else ""

    if actual_title.casefold() != article_title.casefold():
        print(
            f"Article mismatch: requested {article_title!r}, "
            f"received {actual_title!r}"
        )
        return None

    if not description or not source_url:
        return None

    return {
        "description": description,
        "source_name": "Wikipedia",
        "source_url": source_url
    }

def preview_genre_enrichment(limit=5):
    """
    Preview genre descriptions from Wikipedia
    without modifying the database.
    """
    genres = get_genres_needing_descriptions(limit)

    for genre_id, name, musicbrainz_id in genres:
        article_title = get_wikipedia_article_title(name)

        print(f"\nGenre: {name}")
        print(f"Database ID: {genre_id}")
        print(f"MusicBrainz ID: {musicbrainz_id}")
        print(f"Wikipedia article: {article_title}")

        try:
            result = fetch_wikipedia_description(article_title)

            if result:
                print(f"Source: {result['source_url']}")
                print(f"Description: {result['description']}")
            else:
                print("Description: Not found")

        except Exception as exc:
            print(f"Retrieval failed: {exc}")


def save_genre_description(genre_id, description, source_name, source_url):
    """
    Save a verified genre description and its source.
    Never overwrite an existing description.
    """
    query = """
        UPDATE genres
        SET description = %s,
            description_source = %s,
            description_source_url = %s
        WHERE genre_id = %s
          AND (description IS NULL OR TRIM(description) = '')
        RETURNING genre_id;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (description, source_name, source_url, genre_id)
            )
            return cur.fetchone() is not None


def enrich_approved_genres(approved_genre_ids):
    """
    Enrich only explicitly approved genre IDs.
    Existing descriptions are never overwritten.
    """
    if not approved_genre_ids:
        return

    placeholders = ", ".join(["%s"] * len(approved_genre_ids))

    query = f"""
        SELECT genre_id, name
        FROM genres
        WHERE genre_id IN ({placeholders})
          AND (description IS NULL OR TRIM(description) = '')
        ORDER BY genre_id;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, tuple(approved_genre_ids))
            genres = cur.fetchall()

    for genre_id, name in genres:
        article_title = get_wikipedia_article_title(name)

        try:
            result = fetch_wikipedia_description(article_title)

            if not result:
                print(f"Skipped {name}: No description found")
                continue

            saved = save_genre_description(
                genre_id=genre_id,
                description=result["description"],
                source_name=result["source_name"],
                source_url=result["source_url"]
            )

            print(f"{'Saved' if saved else 'Skipped'}: {name}")

        except Exception as exc:
            print(f"Failed {name}: {exc}")


def load_existing_genre_reviews(input_file):
    """
    Load previously exported genre reviews so they can
    be preserved when resuming an interrupted batch.
    """
    try:
        with open(input_file, newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)

            return {
                int(row["genre_id"]): row
                for row in reader
            }

    except FileNotFoundError:
        return {}


def export_genre_enrichment_review(
    limit=25,
    output_file="data_pipeline/data/genres/genre_enrichment_review.csv",
    request_delay=5
):
    """
    Export candidate Wikipedia descriptions for manual review.
    Does not modify PostgreSQL.
    """
    existing_reviews = load_existing_genre_reviews(output_file)

    if existing_reviews:
        genre_ids = list(existing_reviews.keys())

        placeholders = ", ".join(["%s"] * len(genre_ids))

        query = f"""
            SELECT genre_id, name, musicbrainz_id
            FROM genres
            WHERE genre_id IN ({placeholders})
            ORDER BY genre_id;
        """

        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, tuple(genre_ids))
                genres = cur.fetchall()
    else:
        genres = get_genres_needing_descriptions(limit)

    fieldnames = [
        "genre_id",
        "genre_name",
        "musicbrainz_id",
        "wikipedia_title",
        "description",
        "source_name",
        "source_url",
        "approved"
    ]

    with open(output_file + ".tmp", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for genre_id, name, musicbrainz_id in genres:
            article_title = get_wikipedia_article_title(name)

            row = {
                "genre_id": genre_id,
                "genre_name": name,
                "musicbrainz_id": str(musicbrainz_id or ""),
                "wikipedia_title": article_title,
                "description": "",
                "source_name": "",
                "source_url": "",
                "approved": ""
            }

            existing_row = existing_reviews.get(genre_id)

            if existing_row:
                csv_name = existing_row.get("genre_name", "")
                csv_mbid = existing_row.get("musicbrainz_id", "")
                db_mbid = str(musicbrainz_id or "")

                if csv_name != name or csv_mbid != db_mbid:
                    raise ValueError(
                        f"Genre identity mismatch for ID {genre_id}: "
                        f"CSV={csv_name!r}, database={name!r}"
                    )

                row.update({
                    "description": existing_row.get("description", ""),
                    "source_name": existing_row.get("source_name", ""),
                    "source_url": existing_row.get("source_url", ""),
                    "approved": existing_row.get("approved", "")
                })

                if existing_row.get("wikipedia_title") != article_title:
                    row["description"] = ""
                    row["source_name"] = ""
                    row["source_url"] = ""
                    row["approved"] = ""

                    print(f"Article mapping changed: {name}")

            if name.strip().lower() in WIKIPEDIA_SKIP_GENRES:
                writer.writerow(row)
                print(f"Manual review required: {name}")
                continue

            try:
                if row["description"].strip() and row["source_url"].strip():
                    print(f"Already retrieved: {name}")
                    writer.writerow(row)
                    continue

                time.sleep(request_delay)
                result = fetch_wikipedia_description(article_title)

                if result:
                    row["description"] = result["description"]
                    row["source_name"] = result["source_name"]
                    row["source_url"] = result["source_url"]


            except requests.exceptions.HTTPError as exc:

                if exc.response is not None and exc.response.status_code == 429:
                    retry_after = exc.response.headers.get("Retry-After")

                    print("Wikipedia rate limit reached. Stopping batch.")

                    if retry_after:
                        print(f"Retry-After: {retry_after}")
                    else:
                        print("No Retry-After header provided.")

                    writer.writerow(row)

                    for remaining_id, remaining_name, remaining_mbid in genres:
                        if remaining_id <= genre_id:
                            continue

                        remaining_row = existing_reviews.get(remaining_id)

                        if remaining_row:
                            writer.writerow(remaining_row)
                        else:
                            writer.writerow({
                                "genre_id": remaining_id,
                                "genre_name": remaining_name,
                                "musicbrainz_id": str(remaining_mbid or ""),
                                "wikipedia_title": get_wikipedia_article_title(remaining_name),
                                "description": "",
                                "source_name": "",
                                "source_url": "",
                                "approved": ""
                            })

                    break

                print(f"Failed to retrieve {name}: {exc}")


            except requests.exceptions.RequestException as exc:

                print(f"Failed to retrieve {name}: {exc}")

            writer.writerow(row)
            print(f"Processed: {name}")

    os.replace(output_file + ".tmp", output_file)

    print(f"\nReview file updated: {output_file}")


def import_approved_genre_descriptions(
    input_file="data_pipeline/data/genres/genre_enrichment_review.csv"
):
    """
    Import approved descriptions from a reviewed CSV.
    Validate genre identity and preserve existing descriptions.
    """
    with open(input_file, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row["approved"].strip().lower() != "yes":
                continue

            genre_id = int(row["genre_id"])
            genre_name = row["genre_name"].strip()
            description = row["description"].strip()
            source_name = row["source_name"].strip()
            source_url = row["source_url"].strip()

            if not all([description, source_name, source_url]):
                print(f"Skipped {genre_name}: Missing source information")
                continue

            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT name, musicbrainz_id FROM genres WHERE genre_id = %s",
                        (genre_id,)
                    )
                    genre = cur.fetchone()

            if not genre or genre[0] != genre_name:
                print(f"Skipped {genre_name}: Database identity mismatch")
                continue

            csv_mbid = row["musicbrainz_id"].strip()
            db_mbid = str(genre[1]) if genre[1] else ""

            if csv_mbid != db_mbid:
                print(f"Skipped {genre_name}: MusicBrainz ID mismatch")
                continue

            saved = save_genre_description(
                genre_id=genre_id,
                description=description,
                source_name=source_name,
                source_url=source_url
            )

            print(f"{'Saved' if saved else 'Skipped'}: {genre_name}")
