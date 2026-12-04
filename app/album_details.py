from database.connection import get_connection

def get_album_details(album_id):
    """Retrieve album metadata, credited artists, and genres."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    album_id,
                    musicbrainz_id,
                    title,
                    release_date,
                    country,
                    city_or_scene,
                    primary_type,
                    sonic_description,
                    notes
                FROM albums
                WHERE album_id = %s
            """, (album_id,))

            album = cur.fetchone()

            if album is None:
                return None

            (
                album_id,
                musicbrainz_id,
                title,
                release_date,
                country,
                city_or_scene,
                primary_type,
                sonic_description,
                notes,
            ) = album

            cur.execute("""
                SELECT
                    ar.artist_id,
                    ar.name,
                    aa.artist_role,
                    aa.credited_as
                FROM artist_albums aa
                JOIN artists ar
                    ON ar.artist_id = aa.artist_id
                WHERE aa.album_id = %s
                ORDER BY ar.name
            """, (album_id,))

            artists = [
                {
                    "artist_id": artist_id,
                    "name": name,
                    "artist_role": role,
                    "credited_as": credited_as,
                }
                for artist_id, name, role, credited_as
                in cur.fetchall()
            ]

            cur.execute("""
                SELECT
                    g.genre_id,
                    g.name,
                    ag.vote_count
                FROM album_genres ag
                JOIN genres g
                    ON g.genre_id = ag.genre_id
                WHERE ag.album_id = %s
                ORDER BY ag.vote_count DESC NULLS LAST, g.name
            """, (album_id,))

            genres = [
                {
                    "genre_id": genre_id,
                    "name": name,
                    "vote_count": vote_count,
                }
                for genre_id, name, vote_count
                in cur.fetchall()
            ]

    return {
        "album_id": album_id,
        "title": title,
        "musicbrainz_id": (
            str(musicbrainz_id) if musicbrainz_id else None
        ),
        "cover_art_url": (
            f"https://coverartarchive.org/"
            f"release-group/{musicbrainz_id}/front-500"
            if musicbrainz_id else None
        ),
        "release_date": release_date.isoformat() if release_date else None,
        "country": country,
        "city_or_scene": city_or_scene,
        "primary_type": primary_type,
        "sonic_description": sonic_description,
        "notes": notes,
        "artists": artists,
        "genres": genres,
    }
