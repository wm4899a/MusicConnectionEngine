"""Verify continuity of artist network exploration."""

from unittest.mock import Mock, patch

import pytest

from app.main import app
from app.discovery import selected_artist_id


@pytest.mark.parametrize("key", ["a", "b"])
def test_preserve_selected_artist(key):
    with app.test_request_context(
        f"/explore/networks?{key}_id=42"
        f"&{key}_selected_name=Example"
    ):
        assert selected_artist_id(key, "Example") == "42"


@pytest.mark.parametrize("key", ["a", "b"])
def test_changed_artist_name(key):
    with app.test_request_context(
        f"/explore/networks?{key}_id=42"
        f"&{key}_selected_name=Example"
    ):
        assert selected_artist_id(key, "Different") is None


def test_direct_artist_id_navigation():
    with app.test_request_context("/explore/networks?a_id=42"):
        assert selected_artist_id("a", "") == "42"


@pytest.mark.parametrize("key", ["a", "b"])
def test_no_selected_identity(key):
    with app.test_request_context("/explore/networks"):
        assert selected_artist_id(key, "Example") is None


def test_network_preserves_filters_and_identity():
    artist = {
        "artist_id": 1,
        "name": "Example Artist",
        "country": "US",
    }

    model = Mock()
    model.artists = {1: "Example Artist", 2: "Connected Artist"}

    model.walk.return_value = {
        "nodes": [
            {"id": 1, "name": "Example Artist", "depth": 0},
            {"id": 2, "name": "Connected Artist", "depth": 1},
        ],
        "edges": [{
            "source": 1,
            "target": 2,
            "evidence": {
                "kind": "relationship",
                "id": 10,
                "label": "Documented connection",
            },
        }],
        "limit": 150,
        "truncated": False,
        "large_events_skipped": 0,
    }

    with patch(
        "app.discovery.query_rows", return_value=[artist],
    ), patch(
        "app.discovery.load_connections", return_value=model,
    ), app.test_client() as client:
        response = client.get(
            "/explore/networks?a_id=1&depth=2"
            "&filter=1&kind=relationship&kind=recording"
        )

    assert response.status_code == 200

    html = response.get_data(as_text=True)

    assert 'name="a_id"' in html
    assert 'name="a_selected_name"' in html

    assert (
        "a_id=2&amp;depth=2&amp;filter=1"
        "&amp;kind=relationship&amp;kind=recording"
    ) in html

    assert model.walk.call_args.args[:3] == (
        1, 2, ["relationship", "recording"]
    )


@pytest.mark.parametrize("query", [
    "depth=0",
    "depth=5",
    "depth=abc",
    "filter=1&kind=invalid",
    "a_id=invalid",
])
def test_invalid_network_settings(query):
    with app.test_client() as client:
        response = client.get("/explore/networks?" + query)

    assert response.status_code == 400
