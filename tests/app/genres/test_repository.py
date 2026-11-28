from unittest.mock import MagicMock, patch

from app.genres.repository import (
    load_genres,
    load_relationships,
)


def mock_database(mock_connection, rows):
    cursor = MagicMock()

    connection = mock_connection.return_value.__enter__.return_value
    connection.cursor.return_value.__enter__.return_value = cursor

    cursor.fetchall.return_value = rows

    return cursor


@patch("app.genres.repository.get_connection")
def test_load_genres(mock_connection):
    mock_database(mock_connection, [
        (1, "jazz", "Jazz description"),
        (2, "bebop", None),
    ])

    assert load_genres() == [
        {
            "genre_id": 1,
            "name": "jazz",
            "description": "Jazz description",
        },
        {
            "genre_id": 2,
            "name": "bebop",
            "description": None,
        },
    ]


@patch("app.genres.repository.get_connection")
def test_load_relationships(mock_connection):
    mock_database(mock_connection, [
        (1, 2, 1, "subgenre_of", "Wikidata", "https://example.com"),
        (2, 3, 1, "influenced_by", "Wikidata", None),
    ])

    assert load_relationships() == [
        {
            "relationship_id": 1,
            "source_genre_id": 2,
            "target_genre_id": 1,
            "relationship_type": "subgenre_of",
            "source_name": "Wikidata",
            "source_url": "https://example.com",
        },
        {
            "relationship_id": 2,
            "source_genre_id": 3,
            "target_genre_id": 1,
            "relationship_type": "influenced_by",
            "source_name": "Wikidata",
            "source_url": None,
        },
    ]


@patch("app.genres.repository.get_connection")
def test_load_empty_genres(mock_connection):
    mock_database(mock_connection, [])

    assert load_genres() == []


@patch("app.genres.repository.get_connection")
def test_load_empty_relationships(mock_connection):
    mock_database(mock_connection, [])

    assert load_relationships() == []