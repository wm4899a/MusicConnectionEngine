from database.connection import get_connection


def get_artist_profile(artist_name):
    """Retrieve an artist's metadata and linked albums."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    artist_id,
                    name,
                    artist_type,
                    country,
                    region,
                    begin_date,
                    end_date,
                    description
                FROM artists
                WHERE LOWER(name) = LOWER(%s)
                ORDER BY artist_id
                LIMIT 1
            """, (artist_name,))

            artist = cur.fetchone()

            if artist is None:
                return None

            (
                artist_id,
                name,
                artist_type,
                country,
                region,
                begin_date,
                end_date,
                description,
            ) = artist

            cur.execute("""
                SELECT
                    a.album_id,
                    a.title,
                    a.release_date,
                    aa.artist_role,
                    aa.credited_as,
                    a.musicbrainz_id
                FROM artist_albums aa
                JOIN albums a
                    ON a.album_id = aa.album_id
                WHERE aa.artist_id = %s
                ORDER BY a.release_date NULLS LAST, a.title
            """, (artist_id,))

            albums = [
                {
                    "album_id": album_id,
                    "title": title,
                    "release_date": (
                        release_date.isoformat()
                        if release_date else None
                    ),
                    "artist_role": artist_role,
                    "credited_as": credited_as,
                    "musicbrainz_id": (
                        str(musicbrainz_id) if musicbrainz_id else None
                    ),
                    "cover_art_url": (
                        f"https://coverartarchive.org/release-group/{musicbrainz_id}/front-250"
                        if musicbrainz_id else None
                    ),
                }
                for (
                    album_id,
                    title,
                    release_date,
                    artist_role,
                    credited_as,
                    musicbrainz_id,
                ) in cur.fetchall()
            ]

    return {
        "artist_id": artist_id,
        "name": name,
        "artist_type": artist_type,
        "country": country,
        "region": region,
        "begin_date": begin_date.isoformat() if begin_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "description": description,
        "albums": albums,
    }
