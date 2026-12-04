import pytest

from data_pipeline.genres.import_genre_relationships import validate_relationship


def test_valid_relationship():
    result = validate_relationship("Hard Bop", "Jazz", "subgenre_of")

    assert result == ("hard bop", "jazz")


def test_self_relationship_rejected():
    with pytest.raises(ValueError):
        validate_relationship("Jazz", "Jazz", "subgenre_of")


def test_invalid_relationship_type_rejected():
    with pytest.raises(ValueError):
        validate_relationship("Funk", "Soul", "invalid_type")


def test_empty_genre_rejected():
    with pytest.raises(ValueError):
        validate_relationship("", "Jazz", "subgenre_of")

from data_pipeline.genres.import_genre_relationship_batch import (
    import_relationship_csv
)


def test_import_relationship_csv_dry_run():
    path = "tests/data_pipeline/fixtures/test_relationships.csv"

    results = import_relationship_csv(path)

    assert results["total_records"] == 2
    assert len(results["ready_to_import"]) == 0
    assert len(results["duplicates"]) == 2
    assert len(results["errors"]) == 0

def test_circular_subgenre_relationship_rejected(monkeypatch):
    from unittest.mock import MagicMock
    from data_pipeline.genres import import_genre_relationships

    mock_conn = MagicMock()
    mock_cursor = mock_conn.__enter__.return_value.cursor.return_value.__enter__.return_value

    mock_cursor.fetchall.return_value = [
        (1, "jazz"),
        (2, "bebop"),
    ]

    # The recursive query finds Jazz among Bebop's ancestors.
    mock_cursor.fetchone.return_value = (1,)

    monkeypatch.setattr(
        import_genre_relationships,
        "get_connection",
        lambda: mock_conn,
    )

    with pytest.raises(ValueError, match="cycle"):
        import_genre_relationships.insert_genre_relationship(
            "Jazz",
            "Bebop",
            "subgenre_of",
            "Test source",
        )

def test_non_circular_subgenre_relationship_accepted(monkeypatch):
    from unittest.mock import MagicMock
    from data_pipeline.genres import import_genre_relationships

    mock_conn = MagicMock()
    mock_cursor = (
        mock_conn.__enter__
        .return_value.cursor.return_value
        .__enter__.return_value
    )

    mock_cursor.fetchall.return_value = [
        (1, "bebop"),
        (2, "jazz"),
    ]

    # No existing path from Jazz back to Bebop.
    mock_cursor.fetchone.side_effect = [
        None,       # Cycle detection
        (42,),      # Successful INSERT RETURNING relationship_id
    ]

    monkeypatch.setattr(
        import_genre_relationships,
        "get_connection",
        lambda: mock_conn,
    )

    result = import_genre_relationships.insert_genre_relationship(
        "Bebop",
        "Jazz",
        "subgenre_of",
        "Test source",
    )

    assert result == {
        "status": "inserted",
        "relationship_id": 42,
    }

def test_indirect_subgenre_cycle_rejected(monkeypatch):
    from unittest.mock import MagicMock
    from data_pipeline.genres import import_genre_relationships

    mock_conn = MagicMock()
    mock_cursor = (
        mock_conn.__enter__
        .return_value.cursor.return_value
        .__enter__.return_value
    )

    mock_cursor.fetchall.return_value = [
        (1, "bebop"),
        (2, "jazz"),
        (3, "blues"),
    ]

    # The recursive query finds an indirect path back to Bebop.
    mock_cursor.fetchone.return_value = (1,)

    monkeypatch.setattr(
        import_genre_relationships,
        "get_connection",
        lambda: mock_conn,
    )

    with pytest.raises(ValueError, match="cycle"):
        import_genre_relationships.insert_genre_relationship(
            "Blues",
            "Bebop",
            "subgenre_of",
            "Test source",
        )

    # A rejected relationship must never reach the INSERT.
    executed_sql = [
        call.args[0]
        for call in mock_cursor.execute.call_args_list
    ]

    assert not any(
        "INSERT INTO genre_relationships" in sql
        for sql in executed_sql
    )
