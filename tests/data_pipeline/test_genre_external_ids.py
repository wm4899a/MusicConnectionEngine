import pytest

from unittest.mock import MagicMock, patch

from data_pipeline.genres.import_genre_external_ids import (
    link_genre_wikidata_id,
)

@pytest.mark.parametrize(
    "invalid_qid",
    [
        "",
        "12345",
        "Q",
        "Q0",
        "QABC",
        "P12345",
    ],
)
def test_rejects_invalid_wikidata_id(invalid_qid):
    with pytest.raises(ValueError, match="Invalid Wikidata ID"):
        link_genre_wikidata_id("house", invalid_qid)

def test_links_new_wikidata_identity():
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn

    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value

    # Genre exists; no external identity exists yet.
    mock_cursor.fetchone.side_effect = [
        (42,),  # Genre lookup returns genre_id
        (1,),  # INSERT RETURNING id confirms insertion
    ]
    mock_cursor.fetchall.return_value = []

    with patch(
        "data_pipeline.genres.import_genre_external_ids.get_connection",
        return_value=mock_conn,
    ):
        result = link_genre_wikidata_id("House", "Q20502")

    assert result["status"] == "inserted"
    assert mock_cursor.execute.call_count == 3

    insert_sql, insert_params = mock_cursor.execute.call_args.args
    assert "INSERT INTO genre_external_ids" in insert_sql
    assert insert_params == (42, "Q20502")


def test_existing_wikidata_identity_is_idempotent():
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn

    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value

    mock_cursor.fetchone.return_value = (42,)
    mock_cursor.fetchall.return_value = [(42, "Q20502")]

    with patch(
        "data_pipeline.genres.import_genre_external_ids.get_connection",
        return_value=mock_conn,
    ):
        result = link_genre_wikidata_id("House", "Q20502")

    assert result["status"] == "already_exists"
    assert mock_cursor.execute.call_count == 2

def test_rejects_missing_genre():
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value

    # The genre does not exist in PostgreSQL.
    mock_cursor.fetchone.return_value = None

    with patch(
        "data_pipeline.genres.import_genre_external_ids.get_connection",
        return_value=mock_conn,
    ):
        with pytest.raises(ValueError, match="Genre not found"):
            link_genre_wikidata_id("nonexistent genre", "Q20502")


@pytest.mark.parametrize(
    "existing_mapping",
    [
        (42, "Q99999"),  # Same genre, different Wikidata ID
        (99, "Q20502"),  # Same Wikidata ID, different genre
    ],
)
def test_rejects_conflicting_wikidata_identity(existing_mapping):
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value

    mock_cursor.fetchone.return_value = (42,)
    mock_cursor.fetchall.return_value = [existing_mapping]

    with patch(
        "data_pipeline.genres.import_genre_external_ids.get_connection",
        return_value=mock_conn,
    ):
        with pytest.raises(
            ValueError,
            match="Conflicting Wikidata identity mapping",
        ):
            link_genre_wikidata_id("house", "Q20502")

def test_rejects_concurrent_identity_conflict():
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value

    mock_cursor.fetchone.side_effect = [
        (42,),  # Genre exists
        None,   # INSERT RETURNING id found a conflict
    ]
    mock_cursor.fetchall.return_value = []

    with patch(
        "data_pipeline.genres.import_genre_external_ids.get_connection",
        return_value=mock_conn,
    ):
        with pytest.raises(
            ValueError,
            match="mapping changed during insertion",
        ):
            link_genre_wikidata_id("house", "Q20502")