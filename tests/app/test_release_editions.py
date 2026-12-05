from unittest.mock import patch

import pytest

from app.main import app


def test_release_editions():
    result = {
        "album_id": 42,
        "total": 1,
        "editions": [
            {
                "release_id": 1,
                "labels": [
                    {"name": "Example Label"}
                ],
            }
        ],
        "truncated": False,
    }

    with patch(
        "app.release_editions.load_release_editions",
        return_value=result
    ) as loader:

        response = app.test_client().get(
            "/api/explore/albums/42/editions"
        )

    assert response.status_code == 200
    assert response.get_json() == result
    loader.assert_called_once_with(42)


def test_album_without_editions():
    with patch(
        "app.release_editions.load_release_editions",
        return_value={
            "album_id": 42,
            "total": 0,
            "editions": [],
            "truncated": False,
        }
    ):
        response = app.test_client().get(
            "/api/explore/albums/42/editions"
        )

    assert response.status_code == 200
    assert response.get_json()["editions"] == []


@pytest.mark.parametrize("identity", [
    0,
    9223372036854775808,
])
def test_invalid_album_identity(identity):

    with patch(
        "app.release_editions.load_release_editions"
    ) as loader:

        response = app.test_client().get(
            f"/api/explore/albums/{identity}/editions"
        )

    assert response.status_code == 404
    loader.assert_not_called()


def test_missing_album():
    with patch(
        "app.release_editions.load_release_editions",
        return_value=None
    ):
        response = app.test_client().get(
            "/api/explore/albums/42/editions"
        )

    assert response.status_code == 404
