import pytest
from flask import Flask

from app import unified_connections


class FakeEngine:
    def __init__(self):
        self.indices = {1: 0, 2: 1}
        self.calls = []

    def recommend(
        self,
        album_id,
        limit,
        weights,
        different_artist,
        max_per_artist=None,
    ):
        self.calls.append({
            "album_id": album_id,
            "limit": limit,
            "weights": weights,
            "different_artist": different_artist,
            "max_per_artist": max_per_artist,
        })

        return [{
            "album_id": 2,
            "title": "Connected album",
            "ranking_score": 0.6,
            "observed_strength": 0.8,
            "evidence_coverage": 0.75,
        }]

    def compare(self, album_id, candidate_id, weights):
        self.calls.append({
            "album_id": album_id,
            "candidate_id": candidate_id,
            "weights": weights,
        })

        return {
            "reference_album_id": album_id,
            "album_id": candidate_id,
            "ranking_score": 0.6,
        }


@pytest.fixture
def setup(monkeypatch):
    engine = FakeEngine()

    monkeypatch.setattr(
        unified_connections,
        "unified_model",
        lambda: engine,
    )

    app = Flask(__name__)
    app.config["TESTING"] = True

    app.register_blueprint(
        unified_connections.unified_connections_bp
    )

    return app.test_client(), engine


def test_default_recommendations(setup):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/recommendations"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["recommendation_count"] == 1
    assert data["weights"]["genre"] == pytest.approx(0.30)

    assert engine.calls[0] == {
        "album_id": 1,
        "limit": 10,
        "weights": None,
        "different_artist": True,
        "max_per_artist": None,
    }


def test_custom_weights(setup):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/recommendations"
        "?weight_genre=1&weight_audio=3"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["weights"]["genre"] == pytest.approx(0.25)
    assert data["weights"]["audio"] == pytest.approx(0.75)
    assert data["weights"]["history"] == 0

    assert engine.calls[0]["weights"] == {
        "genre": 1,
        "audio": 3,
    }


def test_recommendation_options(setup):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/recommendations"
        "?limit=5&different_artist=0"
    )

    assert response.status_code == 200
    assert engine.calls[0]["limit"] == 5
    assert engine.calls[0]["different_artist"] is False


def test_pairwise_comparison(setup):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/compare/2"
        "?weight_works=1"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["comparison"]["album_id"] == 2
    assert data["weights"]["works"] == 1

    assert engine.calls[0]["candidate_id"] == 2


@pytest.mark.parametrize("path", [
    "/999/recommendations",
    "/999/compare/2",
    "/1/compare/999",
])
def test_unknown_albums(setup, path):
    client, engine = setup

    response = client.get(
        "/api/connections/albums" + path
    )

    assert response.status_code == 404
    assert engine.calls == []


@pytest.mark.parametrize("query", [
    "limit=0",
    "limit=21",
    "limit=abc",
    "different_artist=maybe",
    "weight_genre=-1",
    "weight_genre=nan",
    "weight_genre=inf",
    "weight_genre=abc",
    "weight_genre=0",
    "weight_unknown=1",
    "weight_genre=1&weight_genre=2",
    "limit=1&limit=2",
])
def test_invalid_parameters(setup, query):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/recommendations?"
        + query
    )

    assert response.status_code == 400
    assert engine.calls == []


def test_invalid_comparison_parameters(setup):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/compare/2"
        "?weight_history=-1"
    )

    assert response.status_code == 400
    assert engine.calls == []


@pytest.mark.parametrize("maximum", [1, 2])
def test_artist_diversity_option(setup, maximum):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/recommendations"
        f"?max_per_artist={maximum}"
    )

    assert response.status_code == 200
    assert response.get_json()["max_per_artist"] == maximum
    assert engine.calls[0]["max_per_artist"] == maximum


def test_default_artist_diversity_unrestricted(setup):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/recommendations"
    )

    assert response.status_code == 200
    assert response.get_json()["max_per_artist"] is None
    assert engine.calls[0]["max_per_artist"] is None


@pytest.mark.parametrize("value", [
    "0", "-1", "21", "abc", "1.5"
])
def test_invalid_artist_diversity_option(setup, value):
    client, engine = setup

    response = client.get(
        "/api/connections/albums/1/recommendations"
        f"?max_per_artist={value}"
    )

    assert response.status_code == 400
    assert engine.calls == []
