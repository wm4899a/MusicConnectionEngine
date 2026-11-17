import pytest
from unittest.mock import patch

from data_pipeline.runners.import_genre_identities import (
    import_identity_batch,
)


def test_batch_dry_run_does_not_insert():
    candidate = {
        "musicbrainz_id": "9405d427-8b33-4670-a41a-040e23cef8ce",
        "wikidata_id": "Q20502",
        "genre_id": 42,
        "genre_name": "house",
    }

    with (
        patch(
            "data_pipeline.runners.import_genre_identities.read_identity_candidates",
            return_value=[candidate],
        ),
        patch(
            "data_pipeline.runners.import_genre_identities.validate_identity_candidates",
            return_value={
                "verified": [candidate],
                "unmatched": [],
                "conflicts": [],
            },
        ),
        patch(
            "data_pipeline.runners.import_genre_identities.check_existing_identity_mappings",
            return_value={
                "new": [candidate],
                "already_exists": [],
                "conflicts": [],
            },
        ),
        patch(
            "data_pipeline.runners.import_genre_identities.link_genre_wikidata_id"
        ) as mock_link,
    ):
        import_identity_batch(apply=False)

    mock_link.assert_not_called()

def test_batch_import_uses_musicbrainz_identity():
    candidate = {
        "musicbrainz_id": "9405d427-8b33-4670-a41a-040e23cef8ce",
        "wikidata_id": "Q20502",
        "genre_id": 42,
        "genre_name": "house",
    }

    module = "data_pipeline.runners.import_genre_identities"

    with (
        patch(f"{module}.read_identity_candidates", return_value=[candidate]),
        patch(
            f"{module}.validate_identity_candidates",
            return_value={
                "verified": [candidate],
                "unmatched": [],
                "conflicts": [],
            },
        ),
        patch(
            f"{module}.check_existing_identity_mappings",
            return_value={
                "new": [candidate],
                "already_exists": [],
                "conflicts": [],
            },
        ),
        patch(
            f"{module}.link_genre_wikidata_id",
            return_value={"status": "inserted"},
        ) as mock_link,
    ):
        import_identity_batch(apply=True)

    mock_link.assert_called_once_with(
        "house",
        "Q20502",
        musicbrainz_id="9405d427-8b33-4670-a41a-040e23cef8ce",
    )

@pytest.mark.parametrize(
    "conflict_stage",
    ["validation", "existing_mapping"],
)
def test_batch_import_aborts_on_conflict(conflict_stage):
    module = "data_pipeline.runners.import_genre_identities"

    candidate = {
        "musicbrainz_id": "9405d427-8b33-4670-a41a-040e23cef8ce",
        "wikidata_id": "Q20502",
        "genre_id": 42,
        "genre_name": "house",
    }

    validation = {
        "verified": [candidate],
        "unmatched": [],
        "conflicts": [candidate] if conflict_stage == "validation" else [],
    }

    mappings = {
        "new": [candidate],
        "already_exists": [],
        "conflicts": [candidate] if conflict_stage == "existing_mapping" else [],
    }

    with (
        patch(f"{module}.read_identity_candidates", return_value=[candidate]),
        patch(f"{module}.validate_identity_candidates", return_value=validation),
        patch(f"{module}.check_existing_identity_mappings", return_value=mappings),
        patch(f"{module}.link_genre_wikidata_id") as mock_link,
    ):
        with pytest.raises(ValueError, match="Identity conflicts detected"):
            import_identity_batch(apply=True)

    mock_link.assert_not_called()