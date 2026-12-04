from data_pipeline.genres.import_genres import (
    extract_album_genres,
    normalize_genre_name,
    load_genre
)
import pytest
from unittest.mock import MagicMock, patch

def test_extract_album_genres():
    album_details = {
        "title": "Fela Ransome Kuti and His Koola Lobitos",
        "genres": [
            {
                "id": "a394e4ba-1fff-4fca-a2e8-30e789a8b6e8",
                "name": "highlife",
                "count": 1
            },
            {
                "id": "a715278f-1580-409f-8078-4ffbc800e08b",
                "name": "jazz",
                "count": 1
            }
        ]
    }

    result = extract_album_genres(album_details)

    assert len(result) == 2

    assert result[0]["name"] == "highlife"
    assert result[0]["musicbrainz_id"] == (
        "a394e4ba-1fff-4fca-a2e8-30e789a8b6e8"
    )
    assert result[0]["vote_count"] == 1

    assert result[1]["name"] == "jazz"
    assert result[1]["vote_count"] == 1

def test_normalize_genre_name():
    assert normalize_genre_name("  Jazz  ") == "jazz"
    assert normalize_genre_name("Jazz-Funk") == "jazz-funk"
    assert normalize_genre_name("  Psychedelic   Soul  ") == "psychedelic soul"
    assert normalize_genre_name("") is None
    assert normalize_genre_name(None) is None


def test_load_genre_rejects_conflicting_ids():
    genre_data = {
        "name": "highlife",
        "musicbrainz_id": "00000000-0000-0000-0000-000000000001"
    }

    existing_id = "a394e4ba-1fff-4fca-a2e8-30e789a8b6e8"

    with patch(
        "data_pipeline.genres.import_genres.get_connection"
    ) as mock_connection:
        mock_cursor = MagicMock()

        mock_connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

        mock_cursor.fetchone.side_effect = [
            None,
            (1, existing_id)
        ]

        with pytest.raises(
            ValueError,
            match="Conflicting MusicBrainz IDs"
        ):
            load_genre(genre_data)


def test_extract_album_genres_preserves_negative_votes():
    album_details = {
        "genres": [
            {
                "id": "12345678-1234-1234-1234-123456789abc",
                "name": "Experimental Rock",
                "count": -2
            }
        ]
    }

    result = extract_album_genres(album_details)

    assert len(result) == 1
    assert result[0]["name"] == "experimental rock"
    assert result[0]["vote_count"] == -2


def test_load_genre_reuses_existing_musicbrainz_id():
    genre_data = {
        "name": "highlife music",
        "musicbrainz_id": "a394e4ba-1fff-4fca-a2e8-30e789a8b6e8"
    }

    with patch(
        "data_pipeline.genres.import_genres.get_connection"
    ) as mock_connection:
        mock_cursor = MagicMock()

        mock_connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

        mock_cursor.fetchone.return_value = (1,)

        result = load_genre(genre_data)

        assert result == 1

        # Existing UUID should be reused without an INSERT.
        assert mock_cursor.execute.call_count == 1
        assert "SELECT genre_id" in mock_cursor.execute.call_args.args[0]
