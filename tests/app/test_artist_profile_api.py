from app.main import app


def test_artist_profile_endpoint():
    with app.test_client() as client:
        response = client.get("/api/artists/Brian%20Eno/profile")

        assert response.status_code == 200

        data = response.get_json()

        assert data["name"] == "Brian Eno"
        assert data["country"] == "GB"
        assert isinstance(data["albums"], list)


def test_artist_profile_not_found():
    with app.test_client() as client:
        response = client.get(
            "/api/artists/Nonexistent%20Artist%20123456789/profile"
        )

        assert response.status_code == 404
        assert "error" in response.get_json()


def test_artist_profile_invalid_name():
    with app.test_client() as client:
        response = client.get("/api/artists/%20%20%20/profile")

        assert response.status_code == 400