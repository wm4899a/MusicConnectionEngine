from unittest.mock import patch

from app.main import app


def test_similar_albums_success():
    mock_result = {
        "album_id": 21,
        "title": "2023",
        "recommendations": [
            {
                "album_id": 175,
                "title": "Jefferson Airplane Takes Off",
                "similarity": 0.3638,
                "explanations": []
            }
        ]
    }

    with patch(
        "app.main.get_album_recommendations",
        return_value=mock_result
    ):
        client = app.test_client()
        response = client.get("/api/albums/21/similar")

    assert response.status_code == 200

    data = response.get_json()

    assert data["album_id"] == 21
    assert len(data["recommendations"]) == 1
    assert data["recommendations"][0]["album_id"] == 175


def test_similar_albums_invalid_k():
    client = app.test_client()

    response = client.get("/api/albums/21/similar?k=0")

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_similar_albums_not_found():
    with patch(
        "app.main.get_album_recommendations",
        return_value=None
    ):
        client = app.test_client()
        response = client.get("/api/albums/999999/similar")

    assert response.status_code == 404
    assert "error" in response.get_json()