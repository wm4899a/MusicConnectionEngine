from app.main import app


def test_album_details_endpoint():
    with app.test_client() as client:
        response = client.get("/api/albums/9746")

        assert response.status_code == 200

        album = response.get_json()

        assert album["title"] == "Mixing Colours"
        assert isinstance(album["artists"], list)
        assert isinstance(album["genres"], list)


def test_album_details_not_found():
    with app.test_client() as client:
        response = client.get("/api/albums/999999999")

        assert response.status_code == 404
        assert "error" in response.get_json()

def test_album_cover_art_endpoint():
    with app.test_client() as client:
        response = client.get("/api/albums/9335")

        assert response.status_code == 200

        album = response.get_json()

        assert album["musicbrainz_id"] is not None

        assert album["cover_art_url"] == (
            f"https://coverartarchive.org/"
            f"release-group/{album['musicbrainz_id']}/front-500"
        )
