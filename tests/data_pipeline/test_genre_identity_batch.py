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

def test_validation_rejects_all_conflicting_identities():
    from data_pipeline.runners.import_genre_identities import (
        validate_identity_candidates,
    )

    candidates = [
        {
            "musicbrainz_id": "bab69b07-8bb9-4415-b666-c37609cef80b",
            "wikidata_id": "Q11787389",
        },
        {
            "musicbrainz_id": "e5bba957-8c91-496a-a675-c6d0c6b51c33",
            "wikidata_id": "Q11787389",
        },
    ]

    with patch(
        "data_pipeline.runners.import_genre_identities.get_connection"
    ) as mock_connection:
        cursor = (
            mock_connection.return_value
            .__enter__.return_value
            .cursor.return_value
            .__enter__.return_value
        )

        cursor.fetchall.return_value = [
            (1, "club", candidates[0]["musicbrainz_id"]),
            (2, "dance", candidates[1]["musicbrainz_id"]),
        ]

        result = validate_identity_candidates(candidates)

    assert len(result["verified"]) == 0
    assert len(result["conflicts"]) == 2
    assert len(result["unmatched"]) == 0

def test_discovery_excludes_unresolved_identities(tmp_path):
    from data_pipeline.runners.import_genre_identities import (
        read_identity_candidates,
    )

    csv_file = tmp_path / "genre_identity_discovery.csv"

    csv_file.write_text(
        "source_mbid,source_qid,status\n"
        "9405d427-8b33-4670-a41a-040e23cef8ce,Q20502,unique_match\n"
        "bab69b07-8bb9-4415-b666-c37609cef80b,Q11787389,identity_conflict\n"
        "e5bba957-8c91-496a-a675-c6d0c6b51c33,Q11787389,ambiguous\n",
        encoding="utf-8",
    )

    with patch(
        "data_pipeline.runners.import_genre_identities.SOURCE_FILES",
        [csv_file.name],
    ):
        candidates = read_identity_candidates(data_dir=tmp_path)

    assert len(candidates) == 1
    assert candidates[0]["wikidata_id"] == "Q20502"
