from unittest.mock import MagicMock, patch

from data_pipeline.artists.artist_descriptions import (
    import_artist_descriptions,
)


def test_dry_run_does_not_update_database():
    connection = MagicMock()
    cursor = connection.__enter__.return_value.cursor.return_value.__enter__.return_value

    cursor.fetchall.return_value = [
        (
            70,
            "Brian Eno",
            "Q569003",
            {
                "entities": {
                    "Q569003": {
                        "descriptions": {
                            "en": {"value": "British musician and producer"}
                        }
                    }
                }
            },
        )
    ]

    with patch(
        "data_pipeline.artists.artist_descriptions.get_connection",
        return_value=connection,
    ):
        updated = import_artist_descriptions(limit=1, dry_run=True)

    assert updated == 0
    assert cursor.execute.call_count == 1
    conn = connection.__enter__.return_value

    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()

def test_import_updates_missing_description():
    connection = MagicMock()
    conn = connection.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value

    cursor.fetchall.return_value = [
        (
            70,
            "Brian Eno",
            "Q569003",
            {
                "entities": {
                    "Q569003": {
                        "descriptions": {
                            "en": {"value": "British musician and producer"}
                        }
                    }
                }
            },
        )
    ]

    cursor.rowcount = 1

    with patch(
        "data_pipeline.artists.artist_descriptions.get_connection",
        return_value=connection,
    ):
        updated = import_artist_descriptions(limit=1, dry_run=False)

    assert updated == 1
    assert cursor.execute.call_count == 2

    update_query = cursor.execute.call_args_list[1].args[0]
    update_params = cursor.execute.call_args_list[1].args[1]

    assert "UPDATE artists" in update_query
    assert "NULLIF(TRIM(description), '') IS NULL" in update_query
    assert update_params == ("British musician and producer", 70)

    conn.commit.assert_called_once()
    conn.rollback.assert_not_called()