from unittest.mock import patch

import pytest

from app.main import app


@pytest.mark.parametrize("kind", ["albums", "artists", "genres"])
def test_catalog_preview(kind):
    result = {
        "title": "Example",
        "description": "Documented catalog information"
    }

    with patch(
        "app.quick_previews.load_preview",
        return_value=result
    ) as loader:
        response = app.test_client().get(
            f"/api/explore/previews/{kind}/42"
        )

    assert response.status_code == 200
    assert response.get_json() == result
    loader.assert_called_once_with(kind, 42)


@pytest.mark.parametrize("path", [
    "/api/explore/previews/unknown/1",
    "/api/explore/previews/albums/0",
    "/api/explore/previews/artists/9223372036854775808",
])
def test_invalid_preview(path):
    with patch("app.quick_previews.load_preview") as loader:
        response = app.test_client().get(path)

    assert response.status_code == 404
    loader.assert_not_called()


def test_missing_preview():
    with patch(
        "app.quick_previews.load_preview",
        return_value=None
    ):
        response = app.test_client().get(
            "/api/explore/previews/genres/123"
        )

    assert response.status_code == 404
