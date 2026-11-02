
from flask import Flask, jsonify, render_template, request

from app.graph_builder import build_artist_graph
from app.graph_traversal import find_connection_details
from database.connection import get_connection


app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static"
)


def artist_exists(artist_name):
    """Check whether an artist exists in PostgreSQL."""

    query = """
        SELECT EXISTS (
            SELECT 1
            FROM artists
            WHERE LOWER(name) = LOWER(%s)
        )
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (artist_name,))
            return cur.fetchone()[0]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/artists/<artist_name>/graph")
def get_artist_graph(artist_name):
    """Return documented artist relationships."""

    artist_name = artist_name.strip()

    if not artist_name or len(artist_name) > 120:
        return jsonify({
            "error": "Invalid artist name."
        }), 400

    if not artist_exists(artist_name):
        return jsonify({
            "error": f"Artist '{artist_name}' was not found."
        }), 404

    graph = build_artist_graph(artist_name)

    return jsonify(graph)


@app.route("/api/connections/path")
def get_connection_path():
    """Find a documented connection between two artists."""

    start = request.args.get("start", "").strip()
    target = request.args.get("target", "").strip()

    if not start or not target:
        return jsonify({
            "error": "Both artist names are required."
        }), 400

    if len(start) > 120 or len(target) > 120:
        return jsonify({
            "error": "Artist names are too long."
        }), 400

    if not artist_exists(start):
        return jsonify({
            "error": f"Starting artist '{start}' was not found."
        }), 404

    if not artist_exists(target):
        return jsonify({
            "error": f"Destination artist '{target}' was not found."
        }), 404

    result = find_connection_details(start, target)

    if result is None:
        return jsonify({
            "found": False,
            "message": (
                "No connection found within the current "
                "database and search limits."
            )
        })

    return jsonify({
        "found": True,
        **result
    })
