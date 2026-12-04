"""Traversal algorithms for the genre knowledge graph."""

from collections import deque


def traverse_hierarchy(
    graph,
    genre_id,
    direction,
    max_depth=None
):
    """Discover related genres using breadth-first search."""

    if direction not in {"ancestors", "descendants"}:
        raise ValueError("Invalid traversal direction.")

    if max_depth is not None and max_depth < 0:
        raise ValueError("Maximum depth cannot be negative.")

    if graph.get_genre(genre_id) is None:
        return None

    queue = deque([(genre_id, 0)])
    visited = {genre_id}
    results = []

    while queue:
        current_id, depth = queue.popleft()

        if max_depth is not None and depth >= max_depth:
            continue

        if direction == "ancestors":
            relationships = graph.get_outgoing(
                current_id,
                "subgenre_of"
            )
            endpoint = "target_genre_id"

        else:
            relationships = graph.get_incoming(
                current_id,
                "subgenre_of"
            )
            endpoint = "source_genre_id"

        for relationship in relationships:
            next_id = relationship[endpoint]

            if next_id in visited:
                continue

            visited.add(next_id)

            next_depth = depth + 1

            results.append({
                **graph.get_genre(next_id),
                "depth": next_depth
            })

            queue.append((next_id, next_depth))

    return sorted(
        results,
        key=lambda genre: (
            genre["depth"],
            genre["name"].casefold(),
            genre["genre_id"]
        )
    )


def get_ancestors(graph, genre_id, max_depth=None):
    """Retrieve direct and indirect parent genres."""

    return traverse_hierarchy(
        graph,
        genre_id,
        direction="ancestors",
        max_depth=max_depth
    )


def get_descendants(graph, genre_id, max_depth=None):
    """Retrieve direct and indirect subgenres."""

    return traverse_hierarchy(
        graph,
        genre_id,
        direction="descendants",
        max_depth=max_depth
    )

def traverse_influences(
    graph,
    genre_id,
    direction,
    max_depth=1
):
    """Explore documented directional musical influences."""

    if direction not in {"influenced_by", "has_influenced"}:
        raise ValueError("Invalid influence direction.")

    if max_depth is not None and max_depth < 0:
        raise ValueError("Maximum depth cannot be negative.")

    if graph.get_genre(genre_id) is None:
        return None

    queue = deque([(genre_id, 0)])
    visited = {genre_id}
    results = []

    while queue:
        current_id, depth = queue.popleft()

        if max_depth is not None and depth >= max_depth:
            continue

        if direction == "influenced_by":
            relationships = graph.get_outgoing(
                current_id,
                "influenced_by"
            )
            endpoint = "target_genre_id"

        else:
            relationships = graph.get_incoming(
                current_id,
                "influenced_by"
            )
            endpoint = "source_genre_id"

        for relationship in relationships:
            next_id = relationship[endpoint]

            if next_id in visited:
                continue

            visited.add(next_id)

            next_depth = depth + 1

            results.append({
                **graph.get_genre(next_id),
                "depth": next_depth,
                "relationship": dict(relationship),
            })

            queue.append((next_id, next_depth))

    return sorted(
        results,
        key=lambda genre: (
            genre["depth"],
            genre["name"].casefold(),
            genre["genre_id"]
        )
    )


def get_influences(graph, genre_id, max_depth=1):
    """Retrieve genres that influenced the selected genre."""

    return traverse_influences(
        graph,
        genre_id,
        direction="influenced_by",
        max_depth=max_depth
    )


def get_influenced_genres(graph, genre_id, max_depth=1):
    """Retrieve genres influenced by the selected genre."""

    return traverse_influences(
        graph,
        genre_id,
        direction="has_influenced",
        max_depth=max_depth
    )

def find_genre_path(
    graph,
    start_id,
    target_id,
    max_depth=6,
    relationship_types=None,
):
    """Find a shortest documented connection between two genres."""

    if max_depth is not None and max_depth < 0:
        raise ValueError("Maximum depth cannot be negative.")

    if (
        graph.get_genre(start_id) is None
        or graph.get_genre(target_id) is None
    ):
        return None

    if relationship_types is None:
        relationship_types = {
            "subgenre_of",
            "influenced_by",
            "fusion_of",
            "related_to",
        }

    relationship_types = set(relationship_types)

    queue = deque([
        (start_id, [start_id], [])
    ])

    visited = {start_id}

    while queue:
        current_id, path, connections = queue.popleft()

        if current_id == target_id:
            return {
                "genres": [
                    dict(graph.get_genre(genre_id))
                    for genre_id in path
                ],
                "relationships": connections,
                "hops": len(connections),
            }

        if max_depth is not None and len(connections) >= max_depth:
            continue

        neighbors = []

        for relationship in graph.get_outgoing(current_id):
            neighbors.append((
                relationship["target_genre_id"],
                relationship,
                "forward",
            ))

        for relationship in graph.get_incoming(current_id):
            neighbors.append((
                relationship["source_genre_id"],
                relationship,
                "reverse",
            ))

        neighbors.sort(
            key=lambda item: (
                item[0],
                item[1]["relationship_type"],
                item[2],
            )
        )

        for next_id, relationship, direction in neighbors:

            if relationship["relationship_type"] not in relationship_types:
                continue

            if next_id in visited:
                continue

            visited.add(next_id)

            connection = {
                **relationship,
                "from_genre_id": current_id,
                "to_genre_id": next_id,
                "traversal_direction": direction,
            }

            queue.append((
                next_id,
                path + [next_id],
                connections + [connection],
            ))

    return None

def build_genre_network(
    graph,
    genre_id,
    max_depth=1,
    relationship_types=None,
):
    """Build a visualizable network around a selected genre."""

    if max_depth < 0:
        raise ValueError("Maximum depth cannot be negative.")

    if graph.get_genre(genre_id) is None:
        return None

    if relationship_types is None:
        relationship_types = {
            "subgenre_of",
            "influenced_by",
            "fusion_of",
            "related_to",
        }

    relationship_types = set(relationship_types)

    distances = {genre_id: 0}
    queue = deque([(genre_id, 0)])

    while queue:
        current_id, depth = queue.popleft()

        if depth >= max_depth:
            continue

        relationships = (
            graph.get_outgoing(current_id)
            + graph.get_incoming(current_id)
        )

        for relationship in relationships:

            if relationship["relationship_type"] not in relationship_types:
                continue

            source = relationship["source_genre_id"]
            target = relationship["target_genre_id"]

            next_id = target if source == current_id else source

            if next_id in distances:
                continue

            distances[next_id] = depth + 1
            queue.append((next_id, depth + 1))

    nodes = [
        {
            **graph.get_genre(node_id),
            "id": node_id,
            "label": graph.get_genre(node_id)["name"],
            "depth": depth,
            "type": (
                "central_genre"
                if node_id == genre_id
                else "connected_genre"
            ),
        }
        for node_id, depth in sorted(
            distances.items(),
            key=lambda item: (item[1], item[0]),
        )
    ]

    edges = [
        {
            **relationship,
            "source": relationship["source_genre_id"],
            "target": relationship["target_genre_id"],
        }
        for relationship in graph.relationships
        if relationship["source_genre_id"] in distances
        and relationship["target_genre_id"] in distances
        and relationship["relationship_type"] in relationship_types
    ]

    return {
        "central_genre_id": genre_id,
        "max_depth": max_depth,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
    }