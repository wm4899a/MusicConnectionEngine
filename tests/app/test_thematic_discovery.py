import pytest
from flask import Flask

from app import thematic_discovery as discovery


@pytest.fixture
def client(monkeypatch):

    class FakeIndex:
        recording_ids = (1, 2)

        def search(self, query, processor, *, limit, song_weight, offset=0):
            return [{
                "recording_id": 1,
                "ranking_score": 0.85,
                "song_similarity": 0.85,
                "best_section_similarity": 0.85,
            }]

    monkeypatch.setattr(
        discovery,
        "load_search_model",
        lambda: (FakeIndex(), object()),
    )

    monkeypatch.setattr(
        discovery,
        "recording_metadata",
        lambda ids: {
            1: {
                "title": "Example Song",
                "associated_artists": ["Example Artist"],
            }
        },
    )

    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(discovery.thematic_discovery_bp)

    return app.test_client()


URL = "/api/discovery/themes/search"


def test_valid_search(client):

    response = client.post(
        URL, json={"query": "Songs about belonging"}
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["experimental"] is True
    assert data["searchable_recordings"] == 2
    assert data["results"][0]["title"] == "Example Song"
    assert "lyrics_text" not in data["results"][0]


@pytest.mark.parametrize("payload", [
    {},
    {"query": ""},
    {"query": "   "},
    {"query": 123},
    {"query": "x" * 501},
    {"query": "love", "limit": 0},
    {"query": "love", "limit": 51},
    {"query": "love", "limit": True},
    {"query": "love", "limit": 1.5},
    {"query": "love", "unknown": 1},
    [],
])
def test_invalid_parameters(client, payload):

    response = client.post(URL, json=payload)

    assert response.status_code == 400


def test_invalid_json(client):

    assert client.post(
        URL, data="invalid"
    ).status_code == 400


def test_unavailable_corpus(client, monkeypatch):

    def empty():
        return None, None

    empty.cache_clear = lambda: None

    monkeypatch.setattr(
        discovery, "load_search_model", empty
    )

    assert client.post(
        URL, json={"query": "love"}
    ).status_code == 503
