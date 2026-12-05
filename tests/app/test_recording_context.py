from unittest.mock import patch

import pytest

from app.main import app
from app.recording_context import finite_audio


def test_audio_preserves_zero():
    assert finite_audio({"danceability": 0.0}) == {
        "danceability": 0.0
    }


def test_nonfinite_audio_excluded():
    assert finite_audio({
        "bpm": float("nan"),
        "onset_rate": float("inf"),
        "danceability": None,
        "key_key": "C",
    }) == {"key_key": "C"}


def test_recording_context_endpoint():
    result = {
        "recording_id": 42,
        "audio": {"bpm": 120.0},
        "credits": [],
        "works": [],
        "related_performances": [],
    }

    with patch(
        "app.recording_context.load_recording_context",
        return_value=result,
    ) as loader:

        response = app.test_client().get(
            "/api/explore/recordings/42/context"
        )

    assert response.status_code == 200
    assert response.get_json() == result
    loader.assert_called_once_with(42)


@pytest.mark.parametrize("identity", [
    0,
    9223372036854775808,
])
def test_invalid_recording_id(identity):

    with patch(
        "app.recording_context.load_recording_context"
    ) as loader:

        response = app.test_client().get(
            f"/api/explore/recordings/{identity}/context"
        )

    assert response.status_code == 404
    loader.assert_not_called()


def test_missing_recording_context():

    with patch(
        "app.recording_context.load_recording_context",
        return_value=None,
    ):
        response = app.test_client().get(
            "/api/explore/recordings/42/context"
        )

    assert response.status_code == 404
