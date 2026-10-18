
from database.connection import get_connection


def normalize_genre_name(name):
    """Normalize genre names for consistent database storage."""
    if not isinstance(name, str):
        return None

    normalized = " ".join(name.strip().lower().split())

    return normalized or None


def extract_album_genres(album_details):
    """Extract and normalize genres from MusicBrainz album metadata."""
    genres = []
    seen = set()

    for genre in album_details.get("genres") or []:
        if not isinstance(genre, dict):
            continue

        name = normalize_genre_name(genre.get("name"))
        musicbrainz_id = genre.get("id")

        if not name:
            continue

        # Avoid repeated genre entries in the same response.
        identity = musicbrainz_id or name

        if identity in seen:
            continue

        seen.add(identity)

        vote_count = genre.get("count", 0)

        if not isinstance(vote_count, int) or isinstance(vote_count, bool):
            vote_count = 0

        genres.append({
            "name": name,
            "musicbrainz_id": musicbrainz_id,
            "vote_count": vote_count
        })

    return genres


def load_genre(genre_data):
    """
    Insert a genre or reuse an existing genre.

    MusicBrainz UUIDs are the preferred identity.
    Names provide a fallback for genres without UUIDs.
    """
    query = """
        INSERT INTO genres (
            musicbrainz_id,
            name
        )
        VALUES (
            %(musicbrainz_id)s,
            %(name)s
        )
        ON CONFLICT (name)
        DO UPDATE SET
            musicbrainz_id = COALESCE(
                genres.musicbrainz_id,
                EXCLUDED.musicbrainz_id
            )
        RETURNING genre_id;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            # First check the stable MusicBrainz identifier.
            if genre_data["musicbrainz_id"]:
                cur.execute(
                    """
                    SELECT genre_id
                    FROM genres
                    WHERE musicbrainz_id = %s;
                    """,
                    (genre_data["musicbrainz_id"],)
                )

                result = cur.fetchone()

                if result:
                    return result[0]

            cur.execute(
                """
                SELECT genre_id, musicbrainz_id
                FROM genres
                WHERE name = %s;
                """,
                (genre_data["name"],)
            )

            existing = cur.fetchone()

            if existing:
                genre_id, existing_mb_id = existing
                incoming_mb_id = genre_data["musicbrainz_id"]

                if (
                        existing_mb_id is not None
                        and incoming_mb_id is not None
                        and str(existing_mb_id) != str(incoming_mb_id)
                ):
                    raise ValueError(
                        f"Conflicting MusicBrainz IDs for genre "
                        f"'{genre_data['name']}'"
                    )

            cur.execute(query, genre_data)
            return cur.fetchone()[0]


def link_album_genre(album_id, genre_id, vote_count=0):
    """
    Associate an album with a genre.

    Repeated imports update the vote count without
    creating duplicate relationships.
    """
    query = """
        INSERT INTO album_genres (
            album_id,
            genre_id,
            vote_count
        )
        VALUES (%s, %s, %s)
        ON CONFLICT (album_id, genre_id)
        DO UPDATE SET
            vote_count = EXCLUDED.vote_count;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                query,
                (album_id, genre_id, vote_count)
            )


def import_album_genres(album_id, album_details):
    """
    Extract genres, store them, and link them to an album.

    Returns the number of genre associations processed.
    """
    genres = extract_album_genres(album_details)

    linked_count = 0

    for genre in genres:
        genre_id = load_genre(genre)

        link_album_genre(
            album_id=album_id,
            genre_id=genre_id,
            vote_count=genre["vote_count"]
        )

        linked_count += 1

    print(
        f"Album genres: {linked_count} linked "
        f"(Album ID: {album_id})"
    )

    return linked_count
