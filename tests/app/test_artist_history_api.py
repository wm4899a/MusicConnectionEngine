
from unittest.mock import patch

from app.main import app


def test_artist_history_endpoint_returns_relationships():
    history = {
        "artist_id": 12,
        "name": "Harry Belafonte",
        "wikidata_id": "Q207",
        "relationships": {
            "birthplace": [
                {
                    "wikidata_id": "Q189074",
                    "label": "Harlem",
                }
            ]
        },
    }

    app.config["TESTING"] = True
    client = app.test_client()

    with patch(
        "app.main.get_artist_history",
        return_value=history,
    ) as mock_history:
        response = client.get("/api/artists/Harry%20Belafonte/history")

    assert response.status_code == 200
    assert response.get_json() == history
    mock_history.assert_called_once_with("Harry Belafonte")


def test_artist_history_endpoint_returns_404():
    app.config["TESTING"] = True
    client = app.test_client()

    with patch(
        "app.main.get_artist_history",
        return_value=None,
    ):
        response = client.get("/api/artists/Unknown%20Artist/history")

    assert response.status_code == 404
    assert "error" in response.get_json()


def test_artist_history_endpoint_rejects_invalid_name():
    app.config["TESTING"] = True
    client = app.test_client()

    response = client.get("/api/artists/%20/history")

    assert response.status_code == 400
    assert response.get_json()["error"] == "Invalid artist name."
