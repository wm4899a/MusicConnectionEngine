
from unittest.mock import MagicMock, patch

from app.artist_history import get_artist_history


def test_get_artist_history_groups_relationships():
    cursor = MagicMock()

    cursor.fetchone.return_value = (
        12,
        "Harry Belafonte",
        "Q207",
    )

    cursor.fetchall.return_value = [
        ("birthplace", "Q189074", "Harlem"),
        ("genre", "Q8341", "jazz"),
        ("genre", "Q37073", "pop music"),
    ]

    connection = MagicMock()
    connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

    with patch(
        "app.artist_history.get_connection",
        return_value=connection,
    ):
        result = get_artist_history("Harry Belafonte")

    assert result["artist_id"] == 12
    assert result["name"] == "Harry Belafonte"
    assert result["wikidata_id"] == "Q207"

    assert result["relationships"] == {
        "birthplace": [
            {"wikidata_id": "Q189074", "label": "Harlem"},
        ],
        "genre": [
            {"wikidata_id": "Q8341", "label": "jazz"},
            {"wikidata_id": "Q37073", "label": "pop music"},
        ],
    }


def test_get_artist_history_returns_none_when_missing():
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    connection = MagicMock()
    connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

    with patch(
        "app.artist_history.get_connection",
        return_value=connection,
    ):
        result = get_artist_history("Nonexistent Artist")

    assert result is None

def test_get_artist_history_prioritizes_preferred_birthplace():
    cursor = MagicMock()

    cursor.fetchone.side_effect = [
        (
            12,
            "Harry Belafonte",
            "Q214959",
        ),
        (
            {
                "entities": {
                    "Q214959": {
                        "claims": {
                            "P19": [
                                {
                                    "rank": "preferred",
                                    "mainsnak": {
                                        "datavalue": {
                                            "value": {"id": "Q189074"}
                                        }
                                    },
                                },
                                {
                                    "rank": "normal",
                                    "mainsnak": {
                                        "datavalue": {
                                            "value": {"id": "Q60"}
                                        }
                                    },
                                },
                                {
                                    "rank": "normal",
                                    "mainsnak": {
                                        "datavalue": {
                                            "value": {"id": "Q194037"}
                                        }
                                    },
                                },
                            ]
                        }
                    }
                }
            },
        ),
    ]

    cursor.fetchall.return_value = [
        ("birthplace", "Q189074", "Harlem"),
        ("birthplace", "Q60", "New York City"),
        ("birthplace", "Q194037", "Seraing"),
        ("genre", "Q752785", "calypso"),
    ]

    connection = MagicMock()
    connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

    with patch(
        "app.artist_history.get_connection",
        return_value=connection,
    ):
        result = get_artist_history("Harry Belafonte")

    assert result["relationships"]["birthplace"] == [
        {
            "wikidata_id": "Q189074",
            "label": "Harlem",
            "rank": "preferred",
            "primary": True,
        },
        {
            "wikidata_id": "Q60",
            "label": "New York City",
            "rank": "normal",
            "primary": False,
        },
        {
            "wikidata_id": "Q194037",
            "label": "Seraing",
            "rank": "normal",
            "primary": False,
        },
    ]
