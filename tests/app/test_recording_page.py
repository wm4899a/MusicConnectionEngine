import pytest

from app.main import app


@pytest.fixture
def recording():

    return {
        "recording_id": 85137,
        "title": "Auld Lang Syne",
        "length_ms": 164333,
        "albums": [
            {
                "album_id": 24697,
                "title": "The Gift",
            }
        ],
        "lyrics": {
            "text": "Original test verse.\n\nSecond verse.",
            "language": "sco",
            "source": "synthetic_test",
            "reviewed_summary": "A reviewed interpretation.",
        },
    }


def test_recording_page(monkeypatch, recording):

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda rid: recording,
    )

    with app.test_client() as client:

        response = client.get("/explore/recordings/85137")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert "Auld Lang Syne" in html
        assert "Behind the lyrics" in html
        assert "Original test verse." in html
        assert "A reviewed interpretation." in html
        assert "/explore/albums/24697" in html


def test_recording_without_lyrics(monkeypatch, recording):

    recording["lyrics"] = None

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda rid: recording,
    )

    with app.test_client() as client:

        response = client.get("/explore/recordings/85137")

        assert response.status_code == 200
        assert "Lyrics are not currently available" in (
            response.get_data(as_text=True)
        )


def test_recording_without_review(monkeypatch, recording):

    recording["lyrics"]["reviewed_summary"] = None

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda rid: recording,
    )

    with app.test_client() as client:

        response = client.get("/explore/recordings/85137")

        assert response.status_code == 200
        assert "No reviewed interpretation" in (
            response.get_data(as_text=True)
        )


def test_lyrics_html_escaped(monkeypatch, recording):

    recording["lyrics"]["text"] = "<script>alert(1)</script>"

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda rid: recording,
    )

    with app.test_client() as client:

        html = client.get(
            "/explore/recordings/85137"
        ).get_data(as_text=True)

        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;" in html


def test_recording_page_not_found(monkeypatch):

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda rid: None,
    )

    with app.test_client() as client:

        assert client.get(
            "/explore/recordings/999999999"
        ).status_code == 404


def test_invalid_recording_page_id():

    with app.test_client() as client:

        assert client.get(
            "/explore/recordings/0"
        ).status_code == 404

        assert client.get(
            "/explore/recordings/9223372036854775808"
        ).status_code == 404


def test_recording_has_catalog_navigation(monkeypatch, recording):

    monkeypatch.setattr(
        "app.main.get_recording_details",
        lambda rid: recording,
    )

    with app.test_client() as client:

        response = client.get("/explore/recordings/85137")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert 'class="app-shell catalog-shell"' in html
        assert 'class="sidebar shop-sidebar"' in html
        assert 'aria-label="Music exploration"' in html
        assert "Connection Lab" in html
        assert "My Crates" in html
        assert "css/catalog.css" in html
        assert html.count('id="shop-main"') == 1
