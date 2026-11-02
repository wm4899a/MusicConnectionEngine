from collections import deque

from app.artist_connections import find_artist_connections


def find_connection_details(
    start_artist,
    target_artist,
    max_depth=4,
    max_visited=150
):
    """
    Find a shortest documented connection using BFS.

    Traverses artists already imported into PostgreSQL.
    Returns artist names and supporting relationships.

    The search is limited to protect the application
    from excessively expensive database traversal.
    """

    start_artist = start_artist.strip()
    target_artist = target_artist.strip()

    if not start_artist or not target_artist:
        return None

    queue = deque([
        (start_artist, [start_artist], [])
    ])

    visited = {start_artist.casefold()}

    while queue:
        current_artist, path, relationships = queue.popleft()

        if current_artist.casefold() == target_artist.casefold():
            return {
                "artists": path,
                "relationships": relationships,
                "hops": len(relationships)
            }

        if len(relationships) >= max_depth:
            continue

        connections = find_artist_connections(current_artist)

        for source, relation, direction, target, mbid, imported in connections:

            # Only traverse artists available in our database.
            if not imported:
                continue

            target_key = target.casefold()

            if target_key in visited:
                continue

            if len(visited) >= max_visited:
                continue

            visited.add(target_key)

            next_path = path + [target]

            next_relationships = relationships + [{
                "source": current_artist,
                "target": target,
                "relationship": relation,
                "direction": direction,
                "musicbrainz_id": mbid
            }]

            queue.append((
                target,
                next_path,
                next_relationships
            ))

    return None


def find_connection_path(start_artist, target_artist):
    """Return only artist names for backward compatibility."""

    result = find_connection_details(
        start_artist,
        target_artist
    )

    if result is None:
        return None

    return result["artists"]
