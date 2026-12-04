from app.main import app


def test_recording_with_lyrics(monkeypatch):

    recording = {
        "recording_id": 85137,
        "title": "Auld Lang Syne",
        "length_ms": 164333,
        "albums": [
            {"album_id": 24697, "title": "The Gift"}
        ],
        "lyrics": {
            "lyric_id": 250669,
            "text": "Synthetic test lyrics.",
            "language": "sco",
            "source": "test",
            "source_url": "https://example.invalid",
            "reviewed_summary": "A reviewed interpretation.",
        },
    }

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda recording_id: recording,
    )

    with app.test_client() as client:

        response = client.get("/api/recordings/85137")

        assert response.status_code == 200
        assert response.get_json() == recording
        assert response.headers["Cache-Control"] == "no-store"


def test_recording_without_lyrics(monkeypatch):

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda recording_id: {
            "recording_id": recording_id,
            "title": "Unknown lyrical content",
            "albums": [],
            "lyrics": None,
        },
    )

    with app.test_client() as client:

        response = client.get("/api/recordings/100")

        assert response.status_code == 200
        assert response.get_json()["lyrics"] is None


def test_recording_not_found(monkeypatch):

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda recording_id: None,
    )

    with app.test_client() as client:

        response = client.get("/api/recordings/999999999")

        assert response.status_code == 404
        assert "error" in response.get_json()


def test_invalid_recording_id():

    with app.test_client() as client:

        assert client.get(
            "/api/recordings/0"
        ).status_code == 404

        assert client.get(
            "/api/recordings/9223372036854775808"
        ).status_code == 404
