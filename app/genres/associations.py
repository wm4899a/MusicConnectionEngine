"""Retrieve catalog associations for the genre knowledge graph."""

from database.connection import get_connection
from app.genres.traversal import get_descendants


def resolve_genre_scope(
    graph,
    genre_id,
    include_descendants=False,
    max_depth=None,
):
    """Resolve the genre IDs included in a catalog search."""

    if max_depth is not None and max_depth < 0:
        raise ValueError("Maximum depth cannot be negative.")

    if graph.get_genre(genre_id) is None:
        return None

    genre_ids = {genre_id}

    if include_descendants:
        descendants = get_descendants(
            graph,
            genre_id,
            max_depth=max_depth,
        )

        genre_ids.update(
            genre["genre_id"]
            for genre in descendants
        )

    return sorted(genre_ids)


def validate_pagination(limit, offset):
    """Validate catalog pagination parameters."""

    if not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("Limit must be between 1 and 100.")

    if not isinstance(offset, int) or offset < 0:
        raise ValueError("Offset must be non-negative.")


def get_genre_albums(
    graph,
    genre_id,
    include_descendants=False,
    max_depth=None,
    limit=20,
    offset=0,
):
    """Retrieve albums associated with a genre and its descendants."""

    validate_pagination(limit, offset)

    genre_ids = resolve_genre_scope(
        graph,
        genre_id,
        include_descendants=include_descendants,
        max_depth=max_depth,
    )

    if genre_ids is None:
        return None

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT COUNT(DISTINCT album_id)
                FROM album_genres
                WHERE genre_id = ANY(%s)
            """, (genre_ids,))

            total = cur.fetchone()[0]

            cur.execute("""
                SELECT
                    a.album_id,
                    a.title,
                    a.release_date,
                    a.musicbrainz_id,
                    BOOL_OR(ag.genre_id = %s),
                    ARRAY_AGG(DISTINCT g.name ORDER BY g.name)
                FROM album_genres ag
                JOIN albums a
                    ON a.album_id = ag.album_id
                JOIN genres g
                    ON g.genre_id = ag.genre_id
                WHERE ag.genre_id = ANY(%s)
                GROUP BY
                    a.album_id,
                    a.title,
                    a.release_date,
                    a.musicbrainz_id
                ORDER BY
                    a.release_date NULLS LAST,
                    a.title,
                    a.album_id
                LIMIT %s OFFSET %s
            """, (
                genre_id,
                genre_ids,
                limit,
                offset,
            ))

            albums = [
                {
                    "album_id": album_id,
                    "title": title,
                    "release_date": (
                        release_date.isoformat()
                        if release_date else None
                    ),
                    "musicbrainz_id": (
                        str(musicbrainz_id)
                        if musicbrainz_id else None
                    ),
                    "cover_art_url": (
                        f"https://coverartarchive.org/"
                        f"release-group/{musicbrainz_id}/front-250"
                        if musicbrainz_id else None
                    ),
                    "direct_match": direct_match,
                    "matched_genres": matched_genres,
                }
                for (
                    album_id,
                    title,
                    release_date,
                    musicbrainz_id,
                    direct_match,
                    matched_genres,
                ) in cur.fetchall()
            ]

    return {
        "genre": dict(graph.get_genre(genre_id)),
        "include_descendants": include_descendants,
        "max_depth": max_depth,
        "genre_scope_count": len(genre_ids),
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(albums) < total,
        "albums": albums,
    }

def get_genre_artists(
    graph,
    genre_id,
    include_descendants=False,
    max_depth=None,
    limit=20,
    offset=0,
):
    """Retrieve artists through genre-associated albums."""

    validate_pagination(limit, offset)

    genre_ids = resolve_genre_scope(
        graph,
        genre_id,
        include_descendants=include_descendants,
        max_depth=max_depth,
    )

    if genre_ids is None:
        return None

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT COUNT(DISTINCT aa.artist_id)
                FROM artist_albums aa
                JOIN album_genres ag
                    ON ag.album_id = aa.album_id
                WHERE ag.genre_id = ANY(%s)
            """, (genre_ids,))

            total = cur.fetchone()[0]

            cur.execute("""
                SELECT
                    ar.artist_id,
                    ar.name,
                    ar.artist_type,
                    ar.country,
                    COUNT(DISTINCT aa.album_id),
                    BOOL_OR(ag.genre_id = %s),
                    ARRAY_AGG(DISTINCT g.name ORDER BY g.name)
                FROM artists ar
                JOIN artist_albums aa
                    ON aa.artist_id = ar.artist_id
                JOIN album_genres ag
                    ON ag.album_id = aa.album_id
                JOIN genres g
                    ON g.genre_id = ag.genre_id
                WHERE ag.genre_id = ANY(%s)
                GROUP BY
                    ar.artist_id,
                    ar.name,
                    ar.artist_type,
                    ar.country
                ORDER BY
                    COUNT(DISTINCT aa.album_id) DESC,
                    LOWER(ar.name),
                    ar.artist_id
                LIMIT %s OFFSET %s
            """, (
                genre_id,
                genre_ids,
                limit,
                offset,
            ))

            artists = [
                {
                    "artist_id": artist_id,
                    "name": name,
                    "artist_type": artist_type,
                    "country": country,
                    "matching_album_count": album_count,
                    "direct_match": direct_match,
                    "matched_genres": matched_genres,
                }
                for (
                    artist_id,
                    name,
                    artist_type,
                    country,
                    album_count,
                    direct_match,
                    matched_genres,
                ) in cur.fetchall()
            ]

    return {
        "genre": dict(graph.get_genre(genre_id)),
        "include_descendants": include_descendants,
        "max_depth": max_depth,
        "genre_scope_count": len(genre_ids),
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(artists) < total,
        "artists": artists,
    }
