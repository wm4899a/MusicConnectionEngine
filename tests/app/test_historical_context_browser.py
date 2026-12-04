"""Verify context-first historical discovery."""

from unittest.mock import patch

import pytest

from app.main import app
from app.historical_recommendations import browse_historical_contexts


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setattr(
        "app.explore.query_rows",
        lambda query, params=(): [
            {
                "entity_id": 10,
                "context_type": "social_movement",
            }
        ],
    )

    return {
        "artists": {
            1: "Artist A",
            2: "Artist B",
        },
        "evidence_index": {
            (1, 10): [{
                "context_label": "Example Movement",
                "direct_evidence": [{"source": "Example"}],
            }],
            (2, 10): [{
                "context_label": "Example Movement",
                "strongest_contextual_level": "moderate",
                "direct_evidence": [],
            }],
        },
    }


def test_context_grouping(model):
    contexts = browse_historical_contexts(model)

    assert len(contexts) == 1
    assert contexts[0]["artist_count"] == 2
    assert contexts[0]["context_label"] == "Example Movement"


def test_evidence_distinction(model):
    artists = browse_historical_contexts(model)[0]["artists"]

    assert artists[0]["has_direct_evidence"] is True
    assert artists[1]["has_direct_evidence"] is False
    assert artists[1]["contextual_levels"] == ["moderate"]


def test_context_browser(model):
    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value=model,
    ), app.test_client() as client:
        response = client.get("/explore/history/contexts")

    assert response.status_code == 200
    assert b"Example Movement" in response.data
    assert b"2 associated artists" in response.data


def test_selected_context(model):
    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value=model,
    ), app.test_client() as client:
        response = client.get(
            "/explore/history/contexts?context_id=10"
        )

    assert response.status_code == 200
    assert b"Artist A" in response.data
    assert b"Artist B" in response.data
    assert b"Direct documented association" in response.data
    assert b"Contextual match:" in response.data
    assert b"/explore/artists/1" in response.data


def test_unknown_context(model):
    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value=model,
    ), app.test_client() as client:
        response = client.get(
            "/explore/history/contexts?context_id=999"
        )

    assert response.status_code == 404


@pytest.mark.parametrize("value", ["abc", "0", "-1"])
def test_invalid_context(value):
    with patch(
        "app.historical_recommendations.load_historical_model"
    ) as loader, app.test_client() as client:
        response = client.get(
            f"/explore/history/contexts?context_id={value}"
        )

    assert response.status_code == 400
    loader.assert_not_called()


def test_empty_context_catalog():
    assert browse_historical_contexts({
        "artists": {},
        "evidence_index": {},
    }) == []


def test_historical_context_type_match(model):
    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value=model,
    ), app.test_client() as client:
        response = client.get(
            "/explore/history/contexts?context_type=social_movement"
        )

    assert response.status_code == 200
    assert b"Example Movement" in response.data


def test_historical_context_type_exclusion(model):
    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value=model,
    ), app.test_client() as client:
        response = client.get(
            "/explore/history/contexts?context_type=musical_event"
        )

    assert response.status_code == 200
    assert b"Example Movement" not in response.data


def test_multiple_context_types(model):
    with patch(
        "app.historical_recommendations.load_historical_model",
        return_value=model,
    ), app.test_client() as client:
        response = client.get(
            "/explore/history/contexts"
            "?context_type=musical_event"
            "&context_type=social_movement"
        )

    assert response.status_code == 200
    assert b"Example Movement" in response.data


def test_invalid_context_type():
    with patch(
        "app.historical_recommendations.load_historical_model"
    ) as loader, app.test_client() as client:
        response = client.get(
            "/explore/history/contexts?context_type=invalid"
        )

    assert response.status_code == 400
    loader.assert_not_called()
