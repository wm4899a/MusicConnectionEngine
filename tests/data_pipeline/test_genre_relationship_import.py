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