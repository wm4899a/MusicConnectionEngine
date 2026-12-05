from flask import Flask, jsonify, render_template, request

from app.album_details import get_album_details
from app.recording_details import get_recording_details
from app.album_recommendations import get_album_recommendations
from app.graph_builder import build_artist_graph
from app.graph_traversal import find_connection_details
from app.artist_profiles import get_artist_profile
from database.connection import get_connection
from app.geography import (
    get_country_statistics,
    get_artists_by_country
)
from app.artist_history import get_artist_history
from app.historical_connections import (
    get_artist_id,
    get_historical_connections,
)
from app.genres.routes import genre_bp
from app.explore import explore_bp
from app.discovery import bp as discovery_bp
from app.historical_recommendations import (
    load_historical_model,
    recommend_historical_artists,
)


app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static"
)

app.register_blueprint(genre_bp)
app.register_blueprint(explore_bp)

from app.quick_previews import preview_bp

app.register_blueprint(preview_bp)

from app.recording_context import recording_context_bp

app.register_blueprint(recording_context_bp)

from app.release_editions import release_editions_bp

app.register_blueprint(release_editions_bp)



app.register_blueprint(discovery_bp)

from app.unified_connections import unified_connections_bp

app.register_blueprint(unified_connections_bp)

from app.precomputed_discovery import precomputed_discovery_bp

app.register_blueprint(precomputed_discovery_bp)


from app.thematic_discovery import thematic_discovery_bp

app.register_blueprint(thematic_discovery_bp)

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


@app.route("/connections")
def index():
    return render_template("index.html")

@app.get("/api/artists/<artist_name>/profile")
def artist_profile(artist_name):
    """Return artist metadata and linked albums."""

    artist_name = artist_name.strip()

    if not artist_name or len(artist_name) > 120:
        return jsonify({"error": "Invalid artist name."}), 400

    profile = get_artist_profile(artist_name)

    if profile is None:
        return jsonify({
            "error": f"Artist '{artist_name}' was not found."
        }), 404

    return jsonify(profile)

@app.get("/api/artists/<artist_name>/history")
def artist_history(artist_name):
    """Return an artist's historical and musical relationships."""

    artist_name = artist_name.strip()

    if not artist_name or len(artist_name) > 120:
        return jsonify({"error": "Invalid artist name."}), 400

    history = get_artist_history(artist_name)

    if history is None:
        return jsonify({
            "error": f"Artist '{artist_name}' was not found."
        }), 404

    return jsonify(history)

@app.get("/api/artists/<int:artist_id>/historical-recommendations")
def historical_recommendations(artist_id):
    """Return explainable historical artist recommendations."""

    try:
        k = int(request.args.get("k", "10"))
        min_score = float(
            request.args.get("min_score", "0.0")
        )

    except (TypeError, ValueError):
        return jsonify({
            "error": "Invalid recommendation parameters."
        }), 400

    if not 1 <= k <= 20:
        return jsonify({
            "error": "k must be between 1 and 20."
        }), 400

    if not 0 <= min_score <= 1:
        return jsonify({
            "error": "min_score must be between 0 and 1."
        }), 400

    model = load_historical_model()

    result = recommend_historical_artists(
        model,
        artist_id,
        top_n=k,
        min_score=min_score,
    )

    if result is None:
        return jsonify({
            "error": f"Artist {artist_id} was not found."
        }), 404

    return jsonify(result)

@app.get("/api/connections/history/<artist_name_1>/<artist_name_2>")
def historical_connections(artist_name_1, artist_name_2):
    """Return shared historical relationships between two artists."""
    artist_name_1 = artist_name_1.strip()
    artist_name_2 = artist_name_2.strip()

    if (
        not artist_name_1
        or not artist_name_2
        or len(artist_name_1) > 120
        or len(artist_name_2) > 120
    ):
        return jsonify({"error": "Invalid artist name."}), 400

    artist_id_1 = get_artist_id(artist_name_1)
    artist_id_2 = get_artist_id(artist_name_2)

    if artist_id_1 is None or artist_id_2 is None:
        return jsonify({"error": "One or both artists were not found."}), 404

    return jsonify(
        get_historical_connections(artist_id_1, artist_id_2)
    )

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

@app.get("/api/geography/countries")
def geography_countries():
    """
    Return artist and album statistics grouped by country.
    """
    population = request.args.get("population", "all")

    try:
        countries = get_country_statistics(population)
    except ValueError:
        return jsonify({"error": "Invalid artist population."}), 400
    return jsonify(countries)

@app.get("/api/geography/countries/<country_code>/artists")
def geography_country_artists(country_code):
    """
    Return artists associated with a specific country.
    """
    if len(country_code) != 2 or not country_code.isalpha():
        return jsonify({"error": "Invalid country code."}), 400

    population = request.args.get("population", "all")

    try:
        artists = get_artists_by_country(
            country_code.upper(), population
        )
    except ValueError:
        return jsonify({"error": "Invalid artist population."}), 400

    return jsonify(artists)

@app.get("/api/albums/<int:album_id>/similar")
def similar_albums(album_id):
    """Return similar albums with genre explanations."""

    k = request.args.get("k", default=5, type=int)

    if k < 1 or k > 20:
        return jsonify({
            "error": "k must be between 1 and 20."
        }), 400

    result = get_album_recommendations(album_id, k=k)

    if result is None:
        return jsonify({
            "error": f"Album {album_id} was not found in the recommendation dataset."
        }), 404

    return jsonify(result)

@app.get("/api/albums/<int:album_id>")
def album_details(album_id):
    """Return album metadata, artists, and genres."""

    album = get_album_details(album_id)

    if album is None:
        return jsonify({
            "error": f"Album {album_id} was not found."
        }), 404

    return jsonify(album)


@app.get("/api/recordings/<int:recording_id>")
def recording_details(recording_id):
    """Return recording metadata and authorized lyrical content."""

    if not 1 <= recording_id <= 9223372036854775807:
        return jsonify({"error": "Invalid recording ID."}), 404

    recording = get_recording_details(recording_id)

    if recording is None:
        return jsonify({
            "error": f"Recording {recording_id} was not found."
        }), 404

    response = jsonify(recording)
    response.headers["Cache-Control"] = "no-store"

    return response


@app.get("/explore/recordings/<int:recording_id>")
def recording_page(recording_id):
    """Render an individual song and its available insights."""

    from flask import abort, make_response

    if not 1 <= recording_id <= 9223372036854775807:
        abort(404)

    recording = get_recording_details(recording_id)

    if recording is None:
        abort(404)

    response = make_response(render_template(
        "recording.html",
        recording=recording,
        album_endpoint=f"{explore_bp.name}.album",
    ))

    response.headers["Cache-Control"] = "no-store"

    return response
