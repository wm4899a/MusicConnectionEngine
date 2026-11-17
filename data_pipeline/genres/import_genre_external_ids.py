import re

from database.connection import get_connection

WIKIDATA_QID_PATTERN = re.compile(r"Q[1-9][0-9]*\Z")


def link_genre_wikidata_id(
    genre_name,
    wikidata_id,
    musicbrainz_id=None,
):
    """Associate an existing genre with a Wikidata identity."""

    genre_name = genre_name.strip().lower()
    wikidata_id = wikidata_id.strip()

    if not WIKIDATA_QID_PATTERN.fullmatch(wikidata_id):
        raise ValueError(f"Invalid Wikidata ID: {wikidata_id}")

    with get_connection() as conn:
        with conn.cursor() as cur:
            if musicbrainz_id is not None:
                cur.execute(
                    """
                    SELECT genre_id
                    FROM genres
                    WHERE musicbrainz_id = %s
                    """,
                    (musicbrainz_id,),
                )
            else:
                cur.execute(
                    "SELECT genre_id FROM genres WHERE name = %s",
                    (genre_name,),
                )

            result = cur.fetchone()

            if result is None:
                raise ValueError(f"Genre not found: {genre_name}")

            genre_id = result[0]

            cur.execute(
                """
                SELECT genre_id, external_id
                FROM genre_external_ids
                WHERE (source = 'wikidata' AND genre_id = %s)
                   OR (source = 'wikidata' AND external_id = %s)
                """,
                (genre_id, wikidata_id),
            )

            existing = cur.fetchall()

            for existing_genre_id, existing_qid in existing:
                if (
                    existing_genre_id != genre_id
                    or existing_qid != wikidata_id
                ):
                    raise ValueError(
                        "Conflicting Wikidata identity mapping"
                    )

            if existing:
                return {"status": "already_exists"}

            cur.execute(
                """
                INSERT INTO genre_external_ids
                    (genre_id, source, external_id)
                VALUES (%s, 'wikidata', %s) ON CONFLICT DO NOTHING
                RETURNING id
                """,
                (genre_id, wikidata_id),
            )

            inserted = cur.fetchone()

            if inserted is None:
                raise ValueError(
                    "Wikidata identity mapping changed during insertion; "
                    "verify the existing mapping"
                )

    return {"status": "inserted"}