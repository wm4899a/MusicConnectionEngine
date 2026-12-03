"""Verify configurable catalog pagination."""

from unittest.mock import patch

import pytest

from app.main import app


@pytest.fixture
def client():
    return app.test_client()


@pytest.mark.parametrize("route", ["artists", "albums"])
@pytest.mark.parametrize("size", [5, 10, 20])
def test_catalog_page_size(client, route, size):
    with patch(
        "app.explore.catalog_page",
        return_value=([], 100),
    ) as query:
        response = client.get(
            f"/explore/{route}?page=2&size={size}"
        )

    assert response.status_code == 200
    assert query.call_args.args[-2:] == (2, size)
    assert b"Results per page" in response.data
    assert f"size={size}".encode() in response.data


@pytest.mark.parametrize("route", ["artists", "albums"])
@pytest.mark.parametrize("size", ["0", "-1", "100", "abc"])
def test_invalid_catalog_page_size(client, route, size):
    with patch("app.explore.catalog_page") as query:
        response = client.get(
            f"/explore/{route}?size={size}"
        )

    assert response.status_code == 400
    query.assert_not_called()


def test_discography_page_size(client):
    profile = {
        "artist_id": 1,
        "name": "Example Artist",
        "albums": [
            {
                "album_id": i,
                "title": f"Example Record {i:02d}",
                "cover_art_url": None,
                "release_date": None,
            }
            for i in range(1, 21)
        ],
    }

    info = {
        "summary": {},
        "aliases": [],
        "locations": [],
        "genres": [],
    }

    with patch(
        "app.explore.get_artist_profile",
        return_value=profile,
    ), patch(
        "app.explore.enrichment.artist_information",
        return_value=info,
    ):
        response = client.get(
            "/explore/artists/1?page=2&size=5"
        )

    assert response.status_code == 200

    html = response.get_data(as_text=True)

    assert "Example Record 06" in html
    assert "Example Record 10" in html
    assert "Example Record 05" not in html
    assert "Example Record 11" not in html
    assert "Page 2 of 4" in html
