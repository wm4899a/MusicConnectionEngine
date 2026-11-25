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

def test_recommendation_model_cache():
    import pandas as pd

    from app.album_recommendations import (
        load_recommendation_model,
        invalidate_recommendation_model,
    )

    album_data = pd.DataFrame({
        "album_id": [21, 175],
        "title": ["Album A", "Album B"],
        "musicbrainz_id": [
            "00000000-0000-0000-0000-000000000021",
            "00000000-0000-0000-0000-000000000175",
        ],
        "genre_id": [1, 1],
        "genre_name": ["jazz", "jazz"],
        "vote_count": [1, 1],
    })

    relationships = pd.DataFrame(
        columns=["subgenre", "parent_genre"]
    )

    influences = pd.DataFrame(
        columns=["source_genre", "influenced_by"]
    )

    invalidate_recommendation_model()

    try:
        with (
            patch(
                "app.album_recommendations.load_album_genres",
                return_value=album_data,
            ) as mock_load,
            patch(
                "app.album_recommendations.load_genre_relationships",
                return_value=relationships,
            ),
            patch(
                "app.album_recommendations.load_genre_influences",
                return_value=influences,
            ),
        ):
            first = load_recommendation_model()
            second = load_recommendation_model()

            assert first is second
            assert mock_load.call_count == 1

            invalidate_recommendation_model()

            third = load_recommendation_model()

            assert third is not first
            assert mock_load.call_count == 2

    finally:
        invalidate_recommendation_model()

def test_recommendation_service_integration():
    import pandas as pd
    import pytest

    from app.album_recommendations import (
        get_album_recommendations,
        invalidate_recommendation_model,
    )

    album_data = pd.DataFrame({
        "album_id": [21, 175, 300],
        "title": ["Album A", "Album B", "Album C"],
        "musicbrainz_id": [
            "00000000-0000-0000-0000-000000000021",
            "00000000-0000-0000-0000-000000000175",
            "00000000-0000-0000-0000-000000000300",
        ],
        "genre_id": [1, 2, 3],
        "genre_name": ["hard bop", "jazz", "rock"],
        "vote_count": [1, 1, 1],
    })

    relationships = pd.DataFrame({
        "subgenre": ["hard bop"],
        "parent_genre": ["jazz"],
    })

    influences = pd.DataFrame(
        columns=["source_genre", "influenced_by"]
    )

    invalidate_recommendation_model()

    try:
        with (
            patch(
                "app.album_recommendations.load_album_genres",
                return_value=album_data,
            ),
            patch(
                "app.album_recommendations.load_genre_relationships",
                return_value=relationships,
            ),
            patch(
                "app.album_recommendations.load_genre_influences",
                return_value=influences,
            ),
        ):
            result = get_album_recommendations(21, k=5)

            assert result["album_id"] == 21
            assert result["title"] == "Album A"
            assert len(result["recommendations"]) == 1

            recommendation = result["recommendations"][0]

            assert recommendation["album_id"] == 175
            assert recommendation["title"] == "Album B"
            assert recommendation["cover_art_url"] == (
                "https://coverartarchive.org/release-group/"
                "00000000-0000-0000-0000-000000000175/front-250"
            )
            assert 0 < recommendation["similarity"] <= 1

            explanations = recommendation["explanations"]

            assert explanations[0]["genre"] == "jazz"
            assert explanations[0]["connection_type"] == "hierarchical"

            total_contribution = sum(
                item["cosine_contribution"]
                for item in explanations
            )

            assert total_contribution == pytest.approx(
                recommendation["similarity"]
            )

            assert get_album_recommendations(999) is None

    finally:
        invalidate_recommendation_model()