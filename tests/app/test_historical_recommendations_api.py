import pytest

from app.main import app
from app.historical_recommendations import (
    recommend_historical_artists,
)
from ml.historical_features import (
    build_historical_feature_matrix,
    apply_historical_specificity_weights,
)


@pytest.fixture
def historical_model():
    connections = [
        {
            "artist_id": artist_id,
            "context_entity_id": 10,
            "context_label": "Historical Movement",
            "strongest_contextual_level": "moderate",
            "direct_evidence": [],
            "causal_influence_established": False,
        }
        for artist_id in (1, 2)
    ]

    features = build_historical_feature_matrix(
        [1, 2, 3], connections
    )

    features = apply_historical_specificity_weights(
        features
    )

    return {
        "artists": {
            1: "Artist A",
            2: "Artist B",
            3: "Artist C",
        },
        "features": features,
        "evidence_index": {
            (record["artist_id"], 10): [record]
            for record in connections
        },
    }


@pytest.fixture
def client(monkeypatch, historical_model):
    monkeypatch.setattr(
        "app.main.load_historical_model",
        lambda: historical_model,
    )

    with app.test_client() as client:
        yield client


def test_service_recommendations(historical_model):
    result = recommend_historical_artists(
        historical_model, 1
    )

    assert result["artist_id"] == 1
    assert result["recommendation_count"] == 1
    assert result["historical_features_available"] is True

    recommendation = result["recommendations"][0]

    assert recommendation["artist_id"] == 2
    assert recommendation["historical_similarity"] == (
        pytest.approx(0.45)
    )


def test_service_preserves_provenance(historical_model):
    result = recommend_historical_artists(
        historical_model, 1
    )

    context = result["recommendations"][0][
        "explanation"
    ]["shared_contexts"][0]

    assert context["source_evidence"] == (
        historical_model["evidence_index"][(1, 10)]
    )

    assert context["target_evidence"] == (
        historical_model["evidence_index"][(2, 10)]
    )

    assert context["specificity_weight"] == 1.0


def test_historical_recommendations_endpoint(client):
    response = client.get(
        "/api/artists/1/historical-recommendations"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["recommendation_count"] == 1
    assert data["recommendations"][0]["name"] == "Artist B"


def test_unknown_artist(client):
    response = client.get(
        "/api/artists/99/historical-recommendations"
    )

    assert response.status_code == 404


def test_artist_without_evidence(client):
    response = client.get(
        "/api/artists/3/historical-recommendations"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["historical_features_available"] is False
    assert data["recommendations"] == []


def test_threshold_filtering(client):
    response = client.get(
        "/api/artists/1/historical-recommendations"
        "?min_score=0.9"
    )

    assert response.status_code == 200
    assert response.get_json()["recommendations"] == []


@pytest.mark.parametrize(
    "query",
    [
        "k=0",
        "k=21",
        "k=abc",
        "k=1.5",
        "min_score=-0.1",
        "min_score=1.1",
        "min_score=abc",
        "min_score=nan",
        "min_score=inf",
    ],
)
def test_invalid_parameters(client, query):
    response = client.get(
        "/api/artists/1/historical-recommendations?"
        + query
    )

    assert response.status_code == 400


def test_api_preserves_historical_uncertainty(client):
    response = client.get(
        "/api/artists/1/historical-recommendations"
    )

    data = response.get_json()

    assert data["causal_influence_established"] is False

    explanation = data["recommendations"][0]["explanation"]

    assert explanation["causal_influence_established"] is False
