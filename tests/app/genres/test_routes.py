from unittest.mock import patch

import pytest

from app.main import app
from app.genres.graph import GenreGraph


@pytest.fixture
def client():
    with app.test_client() as client:
        yield client


@pytest.fixture
def graph():
    genres = [
        {"genre_id": 1, "name": "jazz"},
        {"genre_id": 2, "name": "bebop"},
        {"genre_id": 3, "name": "hard bop"},
        {"genre_id": 4, "name": "bossa nova"},
        {"genre_id": 5, "name": "isolated"},
    ]

    relationships = [
        (2, 1, "subgenre_of"),
        (3, 2, "subgenre_of"),
        (4, 1, "influenced_by"),
    ]

    return GenreGraph(
        genres,
        [
            {
                "relationship_id": index,
                "source_genre_id": source,
                "target_genre_id": target,
                "relationship_type": kind,
                "source_name": "Test source",
                "source_url": "https://example.com",
            }
            for index, (source, target, kind)
            in enumerate(relationships, start=1)
        ]
    )


@pytest.fixture(autouse=True)
def mock_graph(graph):
    with patch(
        "app.genres.routes.load_genre_graph",
        return_value=graph,
    ):
        yield


def test_genre_listing(client):
    response = client.get("/api/genres")

    assert response.status_code == 200

    data = response.get_json()

    assert data["total"] == 5
    assert len(data["genres"]) == 5
    assert data["has_more"] is False


def test_genre_search(client):
    response = client.get("/api/genres?q=JAZZ")

    assert response.status_code == 200

    data = response.get_json()

    assert data["total"] == 1
    assert data["genres"][0]["name"] == "jazz"


def test_empty_genre_search(client):
    response = client.get("/api/genres?q=unknown")

    assert response.status_code == 200
    assert response.get_json()["genres"] == []


def test_genre_listing_pagination(client):
    response = client.get("/api/genres?limit=2&offset=1")

    assert response.status_code == 200

    data = response.get_json()

    assert data["total"] == 5
    assert len(data["genres"]) == 2
    assert data["has_more"] is True


def test_genre_details(client):
    response = client.get("/api/genres/1")

    assert response.status_code == 200

    data = response.get_json()

    assert data["name"] == "jazz"
    assert data["relationship_counts"]["subgenres"] == 1
    assert data["relationship_counts"]["has_influenced"] == 1


def test_genre_ancestors(client):
    response = client.get("/api/genres/3/ancestors")

    assert response.status_code == 200

    assert [
        row["genre_id"]
        for row in response.get_json()["ancestors"]
    ] == [2, 1]


def test_genre_descendants(client):
    response = client.get(
        "/api/genres/1/descendants?depth=2"
    )

    assert response.status_code == 200
    assert response.get_json()["total"] == 2


def test_genre_descendant_depth(client):
    response = client.get(
        "/api/genres/1/descendants?depth=1"
    )

    assert response.status_code == 200
    assert response.get_json()["total"] == 1


def test_genre_influences(client):
    response = client.get("/api/genres/1/influences")

    assert response.status_code == 200

    data = response.get_json()

    assert data["influenced_by"] == []
    assert data["has_influenced"][0]["genre_id"] == 4


def test_influence_direction(client):
    response = client.get(
        "/api/genres/4/influences?direction=influenced_by"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["influenced_by"][0]["genre_id"] == 1
    assert "has_influenced" not in data


def test_genre_network(client):
    response = client.get("/api/genres/1/graph")

    assert response.status_code == 200

    data = response.get_json()

    assert data["node_count"] == 3
    assert data["edge_count"] == 2


def test_network_relationship_filter(client):
    response = client.get(
        "/api/genres/1/graph?types=subgenre_of"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["node_count"] == 2

    assert all(
        edge["relationship_type"] == "subgenre_of"
        for edge in data["edges"]
    )


def test_genre_path(client):
    response = client.get(
        "/api/genres/path?start=3&target=4"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["found"] is True
    assert data["hops"] == 3

    assert [
        genre["genre_id"] for genre in data["genres"]
    ] == [3, 2, 1, 4]


def test_genre_path_provenance(client):
    response = client.get(
        "/api/genres/path?start=1&target=4"
    )

    edge = response.get_json()["relationships"][0]

    assert response.status_code == 200
    assert edge["source_name"] == "Test source"
    assert edge["traversal_direction"] == "reverse"


def test_genre_path_not_found(client):
    response = client.get(
        "/api/genres/path?start=5&target=1"
    )

    assert response.status_code == 200
    assert response.get_json()["found"] is False


def test_genre_path_filter(client):
    response = client.get(
        "/api/genres/path?start=3&target=4"
        "&types=subgenre_of"
    )

    assert response.status_code == 200
    assert response.get_json()["found"] is False


def test_same_genre_path(client):
    response = client.get(
        "/api/genres/path?start=1&target=1"
    )

    assert response.status_code == 200
    assert response.get_json()["hops"] == 0


@pytest.mark.parametrize(
    "suffix",
    [
        "",
        "/ancestors",
        "/descendants",
        "/influences",
        "/graph",
        "/albums",
        "/artists",
    ],
)
def test_unknown_genre(client, suffix):
    response = client.get(
        f"/api/genres/999{suffix}"
    )

    assert response.status_code == 404
    assert "error" in response.get_json()


@pytest.mark.parametrize(
    "url",
    [
        "/api/genres?limit=0",
        "/api/genres?limit=101",
        "/api/genres?limit=abc",
        "/api/genres?offset=-1",
        "/api/genres/1/ancestors?depth=-1",
        "/api/genres/1/descendants?depth=11",
        "/api/genres/1/influences?direction=invalid",
        "/api/genres/1/graph?depth=6",
        "/api/genres/1/graph?types=invalid",
        "/api/genres/path?start=1",
        "/api/genres/path?start=abc&target=2",
        "/api/genres/1/albums?limit=0",
        "/api/genres/1/artists?offset=-1",
        "/api/genres/1/albums?include_descendants=invalid",
    ],
)
def test_invalid_parameters(client, url):
    response = client.get(url)

    assert response.status_code == 400
    assert "error" in response.get_json()


@patch("app.genres.routes.get_genre_albums")
def test_genre_album_endpoint(mock_albums, client, graph):
    mock_albums.return_value = {
        "total": 1,
        "albums": [{"album_id": 10}],
    }

    response = client.get(
        "/api/genres/1/albums"
        "?include_descendants=true&depth=2&limit=5&offset=10"
    )

    assert response.status_code == 200
    assert response.get_json()["total"] == 1

    mock_albums.assert_called_once_with(
        graph,
        1,
        include_descendants=True,
        max_depth=2,
        limit=5,
        offset=10,
    )


@patch("app.genres.routes.get_genre_artists")
def test_genre_artist_endpoint(mock_artists, client, graph):
    mock_artists.return_value = {
        "total": 1,
        "artists": [{"artist_id": 10}],
    }

    response = client.get("/api/genres/1/artists")

    assert response.status_code == 200
    assert response.get_json()["total"] == 1

    mock_artists.assert_called_once_with(
        graph,
        1,
        include_descendants=False,
        max_depth=None,
        limit=20,
        offset=0,
    )