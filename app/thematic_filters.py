"""Metadata restrictions for lyrical discovery."""

from database.connection import get_connection


def matching_recordings(*, decade=None, genre_id=None):

    if decade is None and genre_id is None:
        return None

    conditions = []
    params = []

    prefix = ""

    if genre_id is not None:

        prefix = """
            WITH RECURSIVE family(genre_id) AS (
                SELECT %s::bigint

                UNION

                SELECT gr.source_genre_id::bigint
                FROM genre_relationships gr
                JOIN family f
                    ON gr.target_genre_id = f.genre_id
                WHERE gr.relationship_type = 'subgenre_of'
            )
        """

        params.append(genre_id)

        conditions.append("""
            EXISTS (
                SELECT 1
                FROM album_genres ag
                JOIN family f USING (genre_id)
                WHERE ag.album_id = a.album_id
            )
        """)

    if decade is not None:

        conditions.append("""
            COALESCE(
                EXTRACT(YEAR FROM a.release_date)::int,
                substring(
                    a.release_date_raw FROM '^[0-9]{4}'
                )::int
            ) BETWEEN %s AND %s
        """)

        params.extend([decade, decade + 9])

    sql = prefix + """
        SELECT DISTINCT rr.recording_id
        FROM release_recordings rr
        JOIN album_releases rel USING (release_id)
        JOIN albums a USING (album_id)
        WHERE
    """ + " AND ".join(conditions)

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(sql, tuple(params))

            result = {
                row[0] for row in cur.fetchall()
            }

        conn.rollback()

    return result


def filter_options():
    """Return catalog metadata for discovery filters."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                SELECT genre_id, name
                FROM genres
                ORDER BY lower(name), genre_id
            """)

            genres = [
                {"id": rid, "name": name}
                for rid, name in cur.fetchall()
            ]

            cur.execute("""
                SELECT source_genre_id, target_genre_id
                FROM genre_relationships
                WHERE relationship_type = 'subgenre_of'
                ORDER BY source_genre_id, target_genre_id
            """)

            relationships = [
                {"child": child, "parent": parent}
                for child, parent in cur.fetchall()
            ]

            cur.execute("""
                WITH dated AS (
                    SELECT COALESCE(
                        EXTRACT(YEAR FROM release_date)::int,
                        substring(
                            release_date_raw FROM '^[0-9]{4}'
                        )::int
                    ) AS year
                    FROM albums
                )
                SELECT DISTINCT (year / 10) * 10
                FROM dated
                WHERE year BETWEEN 1800 AND 2099
                ORDER BY 1
            """)

            decades = [
                row[0] for row in cur.fetchall()
            ]

        conn.rollback()

    return {
        "genres": genres,
        "relationships": relationships,
        "decades": decades,
    }
