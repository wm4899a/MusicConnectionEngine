"""Verify reference album selection in the Connection Lab."""

from importlib import import_module

import pytest

from app.main import app

explore = import_module("app.explore")


@pytest.fixture
def client(monkeypatch):
    record = {
        "album_id": 42,
        "title": "Example Record",
        "release_date": None,
        "musicbrainz_id": None,
        "artist_names": "Example Artist",
        "cover_art_url": None,
    }

    def fake_query(sql, params=()):
        if "WHERE album_id = %s" in sql:
            return [record.copy()] if params == (42,) else []

        if "strpos" in sql:
            return [record.copy()] if params[0] == "Example" else []

        raise AssertionError(f"Unexpected query: {sql}")

    monkeypatch.setattr(explore, "query_rows", fake_query)
    monkeypatch.setattr(explore, "decorate_albums", lambda rows: rows)

    return app.test_client()


def test_lab_initial_page(client):
    response = client.get("/explore/lab")

    assert response.status_code == 200
    assert b"Connection Lab" in response.data
    assert b"Choose your first record" in response.data
    assert b'id="lab-reference"' not in response.data


def test_lab_search(client):
    response = client.get("/explore/lab?q=Example")

    assert response.status_code == 200
    assert b"Example Record" in response.data
    assert b"Example Artist" in response.data
    assert b"/explore/lab?album_id=42" in response.data


def test_lab_empty_search_results(client):
    response = client.get("/explore/lab?q=Unknown")

    assert response.status_code == 200
    assert b"No matching records" in response.data


def test_lab_reference_selection(client):
    response = client.get("/explore/lab?album_id=42")

    assert response.status_code == 200
    assert b'id="lab-reference"' in response.data
    assert b'data-album-id="42"' in response.data
    assert b"Example Record" in response.data


def test_lab_unknown_reference(client):
    response = client.get("/explore/lab?album_id=999")

    assert response.status_code == 404


@pytest.mark.parametrize("value", ["abc", "0", "-1", "999999999999999999999"])
def test_lab_invalid_reference(client, value):
    response = client.get(f"/explore/lab?album_id={value}")

    assert response.status_code == 400


def test_lab_experiment_controls(client):
    response = client.get("/explore/lab?album_id=42")

    assert response.status_code == 200

    html = response.get_data(as_text=True)

    for dimension in [
        "genre", "instrument", "audio", "personnel",
        "works", "geography", "history",
    ]:
        assert f'id="lab-weight-{dimension}"' in html

    for preset in [
        "default", "sound", "people", "genre", "history"
    ]:
        assert f'data-lab-preset="{preset}"' in html

    assert "/api/connections/albums/42/recommendations" in html
    assert 'id="lab-results"' in html
    assert "connection_lab.js" in html


def test_lab_requires_reference_for_experiments(client):
    response = client.get("/explore/lab")

    assert response.status_code == 200
    assert b'id="lab-form"' not in response.data


def test_lab_pairwise_comparison_panel(client):
    response = client.get("/explore/lab?album_id=42")

    assert response.status_code == 200

    html = response.get_data(as_text=True)

    assert 'id="lab-comparison"' in html
    assert 'id="lab-compare-run"' in html
    assert 'id="lab-comparison-result"' in html
    assert "/api/connections/albums/42/compare/0" in html
    assert "Understand the mathematics" in html


def test_lab_comparison_requires_reference(client):
    response = client.get("/explore/lab")

    assert response.status_code == 200
    assert b'id="lab-comparison"' not in response.data
