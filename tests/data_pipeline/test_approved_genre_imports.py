import csv
import pytest
from unittest.mock import patch

from data_pipeline.runners.import_approved_genres import (
    read_approved_genres,
    import_approved as import_genres,
)
from data_pipeline.runners.import_approved_relationships import (
    read_approved_relationships,
    import_approved as import_relationships,
)


def test_read_approved_genres(tmp_path):
    path = tmp_path / "genres.csv"

    with path.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "genre_approved",
                "status",
                "source_name",
                "source_mbid",
                "source_qid",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "genre_approved": "yes",
            "status": "new_genre",
            "source_name": "Test Genre",
            "source_mbid": "9405d427-8b33-4670-a41a-040e23cef8ce",
            "source_qid": "Q173844",
        })

    result = read_approved_genres(path)

    assert len(result) == 1
    assert result["Q173844"][0] == "test genre"


def test_read_approved_genres_rejects_invalid_uuid(tmp_path):
    path = tmp_path / "invalid.csv"

    with path.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "genre_approved",
                "status",
                "source_name",
                "source_mbid",
                "source_qid",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "genre_approved": "yes",
            "status": "new_genre",
            "source_name": "Invalid Genre",
            "source_mbid": "not-a-valid-uuid",
            "source_qid": "Q173844",
        })

    with pytest.raises(ValueError):
        read_approved_genres(path)


def test_genre_import_dry_run_does_not_write(tmp_path):
    path = tmp_path / "genres.csv"

    with path.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "genre_approved", "status", "source_name",
                "source_mbid", "source_qid",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "genre_approved": "yes",
            "status": "new_genre",
            "source_name": "Test Genre",
            "source_mbid": "9405d427-8b33-4670-a41a-040e23cef8ce",
            "source_qid": "Q173844",
        })

    with patch(
        "data_pipeline.runners.import_approved_genres.inspect_existing",
        return_value=([("test genre", "test-mbid", "Q173844")], []),
    ), patch(
        "data_pipeline.runners.import_approved_genres.load_genre"
    ) as mock_load:
        import_genres(path, apply=False)

    mock_load.assert_not_called()


def test_relationship_reader_accepts_approved_row(tmp_path):
    path = tmp_path / "relationships.csv"

    with path.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "approved", "source_name", "source_mbid",
                "source_qid", "target_name", "target_qid",
                "relationship_type", "source_url",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "approved": "yes",
            "source_name": "Test Genre",
            "source_mbid": "9405d427-8b33-4670-a41a-040e23cef8ce",
            "source_qid": "Q173844",
            "target_name": "house",
            "target_qid": "Q20502",
            "relationship_type": "subgenre_of",
            "source_url": "https://www.wikidata.org/wiki/Q173844",
        })

    relationships = read_approved_relationships(path)

    assert len(relationships) == 1
    assert relationships[0]["source"] == "test genre"
    assert relationships[0]["target"] == "house"


def test_relationship_reader_rejects_invalid_provenance(tmp_path):
    path = tmp_path / "invalid_relationship.csv"

    with path.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "approved", "source_name", "source_mbid",
                "source_qid", "target_name", "target_qid",
                "relationship_type", "source_url",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "approved": "yes",
            "source_name": "Test Genre",
            "source_mbid": "9405d427-8b33-4670-a41a-040e23cef8ce",
            "source_qid": "Q173844",
            "target_name": "house",
            "target_qid": "Q20502",
            "relationship_type": "subgenre_of",
            "source_url": "https://example.com/incorrect",
        })

    with pytest.raises(ValueError):
        read_approved_relationships(path)


def test_relationship_import_dry_run_does_not_write(tmp_path):
    path = tmp_path / "relationships.csv"

    with path.open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "approved", "source_name", "source_mbid",
                "source_qid", "target_name", "target_qid",
                "relationship_type", "source_url",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "approved": "yes",
            "source_name": "Test Genre",
            "source_mbid": "9405d427-8b33-4670-a41a-040e23cef8ce",
            "source_qid": "Q173844",
            "target_name": "house",
            "target_qid": "Q20502",
            "relationship_type": "subgenre_of",
            "source_url": "https://www.wikidata.org/wiki/Q173844",
        })

    with patch(
        "data_pipeline.runners.import_approved_relationships.validate_database_identities"
    ), patch(
        "data_pipeline.runners.import_approved_relationships.insert_genre_relationship"
    ) as mock_insert:
        import_relationships(path, apply=False)

    mock_insert.assert_not_called()
