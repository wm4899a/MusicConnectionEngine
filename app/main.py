from flask import Flask, jsonify, render_template
from app.graph_builder import build_artist_graph

app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static"
)

@app.route("/api/artists/<artist_name>/graph")
def get_artist_graph(artist_name):
    """Return an artist's documented connections as JSON."""

    graph = build_artist_graph(artist_name)

    return jsonify(graph)

@app.route("/")
def index():
    return render_template("index.html")
