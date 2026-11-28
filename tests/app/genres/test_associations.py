from datetime import date
from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest

from app.genres.graph import GenreGraph
from app.genres.associations import (
    resolve_genre_scope,
    validate_pagination,
    get_genre_albums,
    get_genre_artists,
)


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
        {
            "source_genre_id": 2,
            "target_genre_id": 1,
            "relationship_type": "subgenre_of",
        },
        {
            "source_genre_id": 3,
            "target_genre_id": 2,
            "relationship_type": "subgenre_of",
        },
        {
            "source_genre_id": 4,
            "target_genre_id": 1,
            "relationship_type": "influenced_by",
        },
    ]

    return GenreGraph(genres, relationships)


def mock_database(mock_connection, total, rows):
    cursor = MagicMock()

    connection = mock_connection.return_value.__enter__.return_value
    connection.cursor.return_value.__enter__.return_value = cursor

    cursor.fetchone.return_value = (total,)
    cursor.fetchall.return_value = rows

    return cursor


def test_direct_scope(graph):
    assert resolve_genre_scope(graph, 1) == [1]


def test_inclusive_scope(graph):
    assert resolve_genre_scope(
        graph, 1, include_descendants=True
    ) == [1, 2, 3]


def test_scope_depth_limit(graph):
    assert resolve_genre_scope(
        graph, 1,
        include_descendants=True,
        max_depth=1,
    ) == [1, 2]


def test_zero_depth_scope(graph):
    assert resolve_genre_scope(
        graph, 1,
        include_descendants=True,
        max_depth=0,
    ) == [1]


def test_isolated_scope(graph):
    assert resolve_genre_scope(
        graph, 5, include_descendants=True
    ) == [5]


def test_unknown_scope(graph):
    assert resolve_genre_scope(graph, 999) is None


def test_negative_scope_depth(graph):
    with pytest.raises(ValueError):
        resolve_genre_scope(graph, 1, max_depth=-1)


@pytest.mark.parametrize("limit", [0, -1, 101, "20"])
def test_invalid_limit(limit):
    with pytest.raises(ValueError):
        validate_pagination(limit, 0)


@pytest.mark.parametrize("offset", [-1, "10", 1.5])
def test_invalid_offset(offset):
    with pytest.raises(ValueError):
        validate_pagination(20, offset)


def test_valid_pagination():
    validate_pagination(20, 0)
    validate_pagination(100, 50)


@patch("app.genres.associations.get_connection")
def test_album_serialization(mock_connection, graph):
    mbid = UUID("00000000-0000-0000-0000-000000000001")

    mock_database(mock_connection, 1, [
        (
            10,
            "Example Album",
            date(1960, 1, 1),
            mbid,
            True,
            ["jazz"],
        )
    ])

    result = get_genre_albums(graph, 1)
    album = result["albums"][0]

    assert result["total"] == 1
    assert album["album_id"] == 10
    assert album["release_date"] == "1960-01-01"
    assert album["musicbrainz_id"] == str(mbid)
    assert album["cover_art_url"].endswith("/front-250")
    assert album["direct_match"] is True
    assert album["matched_genres"] == ["jazz"]


@patch("app.genres.associations.get_connection")
def test_inclusive_album_association(mock_connection, graph):
    cursor = mock_database(mock_connection, 1, [
        (10, "Example Album", None, None, False, ["bebop"])
    ])

    result = get_genre_albums(
        graph, 1, include_descendants=True
    )

    assert result["genre_scope_count"] == 3
    assert result["albums"][0]["direct_match"] is False
    assert result["albums"][0]["matched_genres"] == ["bebop"]
    assert result["albums"][0]["cover_art_url"] is None
    assert result["albums"][0]["release_date"] is None

    assert cursor.execute.call_args_list[0].args[1] == (
        [1, 2, 3],
    )


@patch("app.genres.associations.get_connection")
def test_album_pagination(mock_connection, graph):
    mock_database(mock_connection, 30, [
        (10, "Example Album", None, None, True, ["jazz"])
    ])

    result = get_genre_albums(
        graph, 1, limit=1, offset=10
    )

    assert result["total"] == 30
    assert result["limit"] == 1
    assert result["offset"] == 10
    assert result["has_more"] is True


@patch("app.genres.associations.get_connection")
def test_empty_album_results(mock_connection, graph):
    mock_database(mock_connection, 0, [])

    result = get_genre_albums(graph, 1)

    assert result["total"] == 0
    assert result["albums"] == []
    assert result["has_more"] is False


@patch("app.genres.associations.get_connection")
def test_unknown_album_genre(mock_connection, graph):
    assert get_genre_albums(graph, 999) is None
    mock_connection.assert_not_called()


@patch("app.genres.associations.get_connection")
def test_artist_serialization(mock_connection, graph):
    mock_database(mock_connection, 1, [
        (10, "Example Artist", "Person", "US", 5, True, ["jazz"])
    ])

    result = get_genre_artists(graph, 1)
    artist = result["artists"][0]

    assert result["total"] == 1
    assert artist["artist_id"] == 10
    assert artist["name"] == "Example Artist"
    assert artist["matching_album_count"] == 5
    assert artist["country"] == "US"
    assert artist["direct_match"] is True
    assert artist["matched_genres"] == ["jazz"]


@patch("app.genres.associations.get_connection")
def test_inclusive_artist_association(mock_connection, graph):
    cursor = mock_database(mock_connection, 1, [
        (10, "Example Artist", "Person", None, 3, False, ["bebop"])
    ])

    result = get_genre_artists(
        graph, 1, include_descendants=True
    )

    assert result["genre_scope_count"] == 3
    assert result["artists"][0]["direct_match"] is False
    assert result["artists"][0]["country"] is None
    assert result["artists"][0]["matched_genres"] == ["bebop"]

    assert cursor.execute.call_args_list[0].args[1] == (
        [1, 2, 3],
    )


@patch("app.genres.associations.get_connection")
def test_artist_pagination(mock_connection, graph):
    mock_database(mock_connection, 30, [
        (10, "Example Artist", "Person", "US", 3, True, ["jazz"])
    ])

    result = get_genre_artists(
        graph, 1, limit=1, offset=10
    )

    assert result["total"] == 30
    assert result["limit"] == 1
    assert result["offset"] == 10
    assert result["has_more"] is True


@patch("app.genres.associations.get_connection")
def test_empty_artist_results(mock_connection, graph):
    mock_database(mock_connection, 0, [])

    result = get_genre_artists(graph, 1)

    assert result["total"] == 0
    assert result["artists"] == []
    assert result["has_more"] is False


@patch("app.genres.associations.get_connection")
def test_unknown_artist_genre(mock_connection, graph):
    assert get_genre_artists(graph, 999) is None
    mock_connection.assert_not_called()
