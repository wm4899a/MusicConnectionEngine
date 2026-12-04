from database.connection import get_connection
from app.posthumous_releases import classify_artist_release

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
                    notes,
                    release_date_raw,
                    release_date_precision,
                    secondary_types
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
                release_date_raw,
                release_date_precision,
                secondary_types,
            ) = album

            cur.execute("""
                SELECT
                    ar.artist_id,
                    ar.name,
                    aa.artist_role,
                    aa.credited_as,
                    ar.artist_type,
                    source.life_span
                FROM artist_albums aa
                JOIN artists ar
                    ON ar.artist_id = aa.artist_id
                LEFT JOIN LATERAL (
                    SELECT raw_data -> 'life-span' AS life_span
                    FROM artist_source_records s
                    WHERE s.artist_id = ar.artist_id
                      AND s.source_name = 'MusicBrainz'
                      AND s.external_id = ar.musicbrainz_id::text
                    ORDER BY s.retrieved_at DESC,
                             s.source_record_id DESC
                    LIMIT 1
                ) source ON TRUE
                WHERE aa.album_id = %s
                ORDER BY ar.name
            """, (album_id,))

            artists = [
                {
                    "artist_id": artist_id,
                    "name": name,
                    "artist_role": role,
                    "credited_as": credited_as,
                    "release_timing": classify_artist_release(
                        release_date_raw,
                        artist_type,
                        life_span,
                    ),
                    "death_date_raw": (
                        life_span.get("end")
                        if artist_type == "Person"
                        and isinstance(life_span, dict)
                        and life_span.get("ended") is True
                        else None
                    ),
                }
                for (
                    artist_id, name, role, credited_as,
                    artist_type, life_span
                )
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
        "release_date_raw": release_date_raw,
        "release_date_precision": release_date_precision,
        "secondary_types": secondary_types or [],
        "country": country,
        "city_or_scene": city_or_scene,
        "primary_type": primary_type,
        "sonic_description": sonic_description,
        "notes": notes,
        "artists": artists,
        "genres": genres,
    }
