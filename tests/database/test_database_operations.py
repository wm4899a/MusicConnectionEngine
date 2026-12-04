from unittest.mock import MagicMock, patch

from data_pipeline.albums.import_albums import (
    get_database_artist_id,
    link_album_credits,
    save_album_source
)


def test_get_database_artist_id():
    with patch("data_pipeline.albums.import_albums.get_connection") as mock_connection:
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = (5,)

        mock_connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

        result = get_database_artist_id(
            "0caf8763-7875-4f47-8bce-9932c6629604"
        )

        assert result == 5
        mock_cursor.execute.assert_called_once()


def test_get_database_artist_id_not_found():
    with patch("data_pipeline.albums.import_albums.get_connection") as mock_connection:
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = None

        mock_connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

        result = get_database_artist_id(
            "12345678-1234-1234-1234-123456789abc"
        )

        assert result is None
        mock_cursor.execute.assert_called_once()


def test_link_album_credits_imports_missing_artist():
    album_details = {
        "artist-credit": [
            {
                "name": "Nigeria 70",
                "artist": {
                    "id": "517e8c0e-0232-4e31-89c8-038c3cf01f60",
                    "name": "Nigeria 70"
                }
            }
        ]
    }

    with (
        patch(
            "data_pipeline.albums.import_albums.get_database_artist_id",
            return_value=None
        ),
        patch(
            "data_pipeline.albums.import_albums.import_artist",
            return_value=6
        ) as mock_import,
        patch(
            "data_pipeline.albums.import_albums.link_artist_album"
        ) as mock_link
    ):
        result = link_album_credits(
            album_id=15,
            album_details=album_details
        )

        assert result == (1, 0)

        mock_import.assert_called_once_with(
            "517e8c0e-0232-4e31-89c8-038c3cf01f60"
        )

        mock_link.assert_called_once_with(
            artist_id=6,
            album_id=15,
            artist_role="primary",
            credited_as="Nigeria 70"
        )


def test_link_album_credits_handles_failed_artist_import():
    album_details = {
        "artist-credit": [
            {
                "name": "Unknown Artist",
                "artist": {
                    "id": "12345678-1234-1234-1234-123456789abc",
                    "name": "Unknown Artist"
                }
            }
        ]
    }

    with (
        patch(
            "data_pipeline.albums.import_albums.get_database_artist_id",
            return_value=None
        ),
        patch(
            "data_pipeline.albums.import_albums.import_artist",
            return_value=None
        ) as mock_import,
        patch(
            "data_pipeline.albums.import_albums.link_artist_album"
        ) as mock_link
    ):
        result = link_album_credits(
            album_id=20,
            album_details=album_details
        )

        assert result == (0, 1)

        mock_import.assert_called_once_with(
            "12345678-1234-1234-1234-123456789abc"
        )

        mock_link.assert_not_called()


def test_save_album_source_uses_duplicate_check():
    raw_data = {
        "id": "3a8827e2-95d3-3770-a150-1d1a640da5ab",
        "title": "Funkdafied"
    }

    with patch(
        "data_pipeline.albums.import_albums.get_connection"
    ) as mock_connection:
        mock_cursor = MagicMock()

        mock_connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

        save_album_source(
            album_id=9,
            source_name="MusicBrainz",
            external_id=raw_data["id"],
            raw_data=raw_data
        )

        mock_cursor.execute.assert_called_once()

        query, parameters = mock_cursor.execute.call_args.args

        assert "NOT EXISTS" in query
        assert parameters[0] == 9
        assert parameters[1] == "MusicBrainz"
        assert parameters[2] == raw_data["id"]
        assert parameters[4] == 9
