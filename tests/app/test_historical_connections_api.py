from unittest.mock import patch
from app.main import app

from app.historical_connections import get_artists_by_historical_entity


def test_historical_connections_success():
    expected = {
        "source_artist_id": 12,
        "target_artist_id": 42,
        "total_shared_facts": 1,
        "connections": {
            "historical_social": [],
            "musical": [
                {
                    "source_property": "genre",
                    "target_property": "genre",
                    "wikidata_id": "Q37073",
                    "label": "pop music",
                }
            ],
            "geographical": [],
            "professional": [],
        },
    }

    with (
        patch(
            "app.main.get_artist_id",
            side_effect=[12, 42],
        ) as mock_lookup,
        patch(
            "app.main.get_historical_connections",
            return_value=expected,
        ) as mock_connections,
    ):
        response = app.test_client().get(
            "/api/connections/history/Harry%20Belafonte/Odetta"
        )

    assert response.status_code == 200
    assert response.get_json() == expected
    assert mock_lookup.call_count == 2
    mock_connections.assert_called_once_with(12, 42)


def test_historical_connections_missing_artist():
    with (
        patch("app.main.get_artist_id", side_effect=[12, None]),
        patch("app.main.get_historical_connections") as mock_connections,
    ):
        response = app.test_client().get(
            "/api/connections/history/Harry%20Belafonte/Unknown"
        )

    assert response.status_code == 404
    assert response.get_json()["error"] == "One or both artists were not found."
    mock_connections.assert_not_called()


def test_historical_connections_invalid_name():
    with (
        patch("app.main.get_artist_id") as mock_lookup,
        patch("app.main.get_historical_connections") as mock_connections,
    ):
        response = app.test_client().get(
            "/api/connections/history/%20/Odetta"
        )

    assert response.status_code == 400
    assert response.get_json()["error"] == "Invalid artist name."
    mock_lookup.assert_not_called()
    mock_connections.assert_not_called()

    def test_get_artists_by_historical_entity():
        cursor = MagicMock()
        cursor.fetchall.return_value = [
            (12, "Harry Belafonte", "occupation"),
            (699, "Nina Simone", "occupation"),
            (73, "Odetta", "occupation"),
            (3117, "Rev. C.L. Franklin", "occupation"),
        ]

        connection = MagicMock()
        connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

        with patch(
                "app.historical_connections.get_connection",
                return_value=connection,
        ):
            result = get_artists_by_historical_entity("Q1021386", limit=20)

        assert len(result) == 4
        assert result[0] == {
            "artist_id": 12,
            "name": "Harry Belafonte",
            "relationship_type": "occupation",
        }

        assert result[1]["name"] == "Nina Simone"
        assert result[2]["name"] == "Odetta"
        assert result[3]["name"] == "Rev. C.L. Franklin"

        cursor.execute.assert_called_once()
        assert cursor.execute.call_args.args[1] == ("Q1021386", 20)

    def test_get_artists_by_historical_entity_no_results():
        cursor = MagicMock()
        cursor.fetchall.return_value = []

        connection = MagicMock()
        connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

        with patch(
                "app.historical_connections.get_connection",
                return_value=connection,
        ):
            result = get_artists_by_historical_entity("Q999999999")

        assert result == []
        assert cursor.execute.call_args.args[1] == ("Q999999999", 50)
