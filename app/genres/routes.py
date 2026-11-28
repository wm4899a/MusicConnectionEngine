"""REST API endpoints for the genre knowledge graph."""

from flask import Blueprint, jsonify, request

from app.genres.graph import load_genre_graph
from app.genres.traversal import (
    get_ancestors,
    get_descendants,
    get_influences,
    get_influenced_genres,
    build_genre_network,
    find_genre_path,
)
from app.genres.associations import (
    get_genre_albums,
    get_genre_artists,
)


genre_bp = Blueprint(
    "genres",
    __name__,
    url_prefix="/api/genres",
)


def get_integer_parameter(name, default, minimum, maximum=None):
    """Retrieve and validate an integer query parameter."""

    raw = request.args.get(name)

    if raw is None:
        return default

    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer.") from None

    if value < minimum:
        raise ValueError(
            f"{name} must be at least {minimum}."
        )

    if maximum is not None and value > maximum:
        raise ValueError(
            f"{name} must not exceed {maximum}."
        )

    return value

def get_boolean_parameter(name, default=False):
    """Retrieve and validate a boolean query parameter."""

    raw = request.args.get(name)

    if raw is None:
        return default

    value = raw.strip().lower()

    if value in {"true", "1"}:
        return True

    if value in {"false", "0"}:
        return False

    raise ValueError(f"{name} must be true or false.")

def get_relationship_types():
    """Retrieve and validate requested relationship types."""

    allowed = {
        "subgenre_of",
        "influenced_by",
        "fusion_of",
        "related_to",
    }

    raw = request.args.get("types")

    if raw is None:
        return None

    requested = {
        value.strip()
        for value in raw.split(",")
    }

    if not requested.issubset(allowed):
        raise ValueError("Invalid relationship type.")

    return requested

@genre_bp.get("")
def list_genres():
    """Return a searchable, paginated genre catalog."""

    try:
        limit = get_integer_parameter("limit", 20, 1, 100)
        offset = get_integer_parameter("offset", 0, 0)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    query = request.args.get("q", "").strip().casefold()

    if len(query) > 255:
        return jsonify({
            "error": "Search query is too long."
        }), 400

    graph = load_genre_graph()

    genres = [
        genre
        for genre in graph.genres.values()
        if query in genre["name"].casefold()
    ]

    genres.sort(
        key=lambda genre: (
            genre["name"].casefold(),
            genre["genre_id"],
        )
    )

    total = len(genres)
    page = genres[offset:offset + limit]

    return jsonify({
        "query": query,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(page) < total,
        "genres": page,
    })


@genre_bp.get("/<int:genre_id>")
def genre_details(genre_id):
    """Return genre metadata and direct relationship counts."""

    graph = load_genre_graph()
    genre = graph.get_genre(genre_id)

    if genre is None:
        return jsonify({
            "error": f"Genre {genre_id} was not found."
        }), 404

    return jsonify({
        **genre,
        "relationship_counts": {
            "parents": len(
                graph.get_outgoing(genre_id, "subgenre_of")
            ),
            "subgenres": len(
                graph.get_incoming(genre_id, "subgenre_of")
            ),
            "influenced_by": len(
                graph.get_outgoing(genre_id, "influenced_by")
            ),
            "has_influenced": len(
                graph.get_incoming(genre_id, "influenced_by")
            ),
        },
    })

def hierarchy_response(genre_id, traversal, result_key):
    """Build a response for hierarchical genre traversal."""

    try:
        depth = get_integer_parameter("depth", 3, 0, 10)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    graph = load_genre_graph()
    genre = graph.get_genre(genre_id)

    if genre is None:
        return jsonify({
            "error": f"Genre {genre_id} was not found."
        }), 404

    results = traversal(
        graph,
        genre_id,
        max_depth=depth,
    )

    return jsonify({
        "genre": genre,
        "max_depth": depth,
        "total": len(results),
        result_key: results,
    })


@genre_bp.get("/<int:genre_id>/ancestors")
def genre_ancestors(genre_id):
    """Return direct and indirect parent genres."""

    return hierarchy_response(
        genre_id,
        get_ancestors,
        "ancestors",
    )


@genre_bp.get("/<int:genre_id>/descendants")
def genre_descendants(genre_id):
    """Return direct and indirect subgenres."""

    return hierarchy_response(
        genre_id,
        get_descendants,
        "descendants",
    )

@genre_bp.get("/<int:genre_id>/influences")
def genre_influences(genre_id):
    """Return documented musical influence relationships."""

    try:
        depth = get_integer_parameter("depth", 1, 0, 10)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    direction = request.args.get("direction", "both")

    if direction not in {
        "both",
        "influenced_by",
        "has_influenced",
    }:
        return jsonify({
            "error": "Invalid influence direction."
        }), 400

    graph = load_genre_graph()
    genre = graph.get_genre(genre_id)

    if genre is None:
        return jsonify({
            "error": f"Genre {genre_id} was not found."
        }), 404

    result = {
        "genre": genre,
        "max_depth": depth,
        "direction": direction,
    }

    if direction in {"both", "influenced_by"}:
        result["influenced_by"] = get_influences(
            graph,
            genre_id,
            max_depth=depth,
        )

    if direction in {"both", "has_influenced"}:
        result["has_influenced"] = get_influenced_genres(
            graph,
            genre_id,
            max_depth=depth,
        )

    return jsonify(result)

@genre_bp.get("/<int:genre_id>/graph")
def genre_network(genre_id):
    """Return a visualizable genre relationship network."""

    try:
        depth = get_integer_parameter("depth", 1, 0, 5)
        relationship_types = get_relationship_types()

    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    graph = load_genre_graph()

    result = build_genre_network(
        graph,
        genre_id,
        max_depth=depth,
        relationship_types=relationship_types,
    )

    if result is None:
        return jsonify({
            "error": f"Genre {genre_id} was not found."
        }), 404

    return jsonify(result)

@genre_bp.get("/path")
def genre_path():
    """Find a shortest documented connection between genres."""

    try:
        start_id = get_integer_parameter("start", None, 1)
        target_id = get_integer_parameter("target", None, 1)
        depth = get_integer_parameter("depth", 6, 0, 10)
        relationship_types = get_relationship_types()

    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    if start_id is None or target_id is None:
        return jsonify({
            "error": "Both genre IDs are required."
        }), 400

    graph = load_genre_graph()

    if graph.get_genre(start_id) is None:
        return jsonify({
            "error": f"Genre {start_id} was not found."
        }), 404

    if graph.get_genre(target_id) is None:
        return jsonify({
            "error": f"Genre {target_id} was not found."
        }), 404

    result = find_genre_path(
        graph,
        start_id,
        target_id,
        max_depth=depth,
        relationship_types=relationship_types,
    )

    if result is None:
        return jsonify({
            "found": False,
            "message": (
                "No connection found within the current "
                "database and search limits."
            ),
        })

    return jsonify({
        "found": True,
        **result,
    })

def catalog_response(genre_id, retrieve_catalog):
    """Build a paginated genre catalog response."""

    try:
        limit = get_integer_parameter("limit", 20, 1, 100)
        offset = get_integer_parameter("offset", 0, 0)
        depth = get_integer_parameter("depth", None, 0, 10)

        include_descendants = get_boolean_parameter(
            "include_descendants",
            default=False,
        )

    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    graph = load_genre_graph()

    result = retrieve_catalog(
        graph,
        genre_id,
        include_descendants=include_descendants,
        max_depth=depth,
        limit=limit,
        offset=offset,
    )

    if result is None:
        return jsonify({
            "error": f"Genre {genre_id} was not found."
        }), 404

    return jsonify(result)


@genre_bp.get("/<int:genre_id>/albums")
def genre_albums(genre_id):
    """Return albums associated with a selected genre."""

    return catalog_response(
        genre_id,
        get_genre_albums,
    )


@genre_bp.get("/<int:genre_id>/artists")
def genre_artists(genre_id):
    """Return artists associated with a selected genre."""

    return catalog_response(
        genre_id,
        get_genre_artists,
    )
