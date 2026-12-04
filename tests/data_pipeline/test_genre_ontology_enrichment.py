from unittest.mock import Mock, patch

import pytest

from data_pipeline.clients.wikidata_sparql_client import (
    build_genre_enrichment_query,
    find_genre_relationships_by_wikidata_ids,
)
from data_pipeline.runners.enrich_genre_ontology import build_candidates


A = "7dc2b20f-3953-4874-b9bf-41b8ba06d20c"
B = "54c01942-22fd-4184-9877-1db0089b18f1"


def test_enrichment_query_includes_target_musicbrainz_identity():
    query = build_genre_enrichment_query(["Q221772", "Q8341"])
    assert "wd:Q221772" in query
    assert "wdt:P279" in query
    assert "wdt:P737" in query
    assert "?relatedGenre wdt:P8052 ?relatedMbid" in query
    assert "wdt:P361" not in query


def test_enrichment_query_rejects_unsafe_qid():
    with pytest.raises(ValueError):
        build_genre_enrichment_query(["Q221772 } UNION { ?a ?b ?c"])


def test_relationship_parser_and_batching():
    response = Mock()
    response.json.return_value = {"results": {"bindings": [{
        "genre": {"value": "http://www.wikidata.org/entity/Q221772"},
        "relationship": {"value": "http://www.wikidata.org/prop/direct/P737"},
        "relatedGenre": {"value": "http://www.wikidata.org/entity/Q8341"},
        "relatedGenreLabel": {"value": "jazz"},
        "relatedMbid": {"value": B},
    }]}}
    with patch("data_pipeline.clients.wikidata_sparql_client.requests.get", return_value=response) as getter, \
         patch("data_pipeline.clients.wikidata_sparql_client.time.sleep") as sleeper:
        rows = find_genre_relationships_by_wikidata_ids(["Q221772", "Q221772", "Q12"], batch_size=1)
    assert getter.call_count == 2
    sleeper.assert_called_once()
    assert rows[0] == {
        "source_qid": "Q221772", "target_qid": "Q8341",
        "target_label": "jazz", "target_mbid": B, "property_id": "P737",
    }


def test_candidates_distinguish_known_and_new_genres():
    existing = [("acid jazz", A), ("acid house", B)]
    matches = {A: [{"wikidata_id": "Q221772", "label": "acid jazz"}]}
    statements = [
        {"source_qid": "Q221772", "target_qid": "Q88", "property_id": "P279",
         "target_label": "acid house", "target_mbid": B},
        {"source_qid": "Q221772", "target_qid": "Q99", "property_id": "P737",
         "target_label": "new genre", "target_mbid": "e009a9c2-c20c-40d9-9bb6-4e098676ea9c"},
        {"source_qid": "Q221772", "target_qid": "Q100", "property_id": "P737",
         "target_label": "unidentified", "target_mbid": ""},
    ]
    rows = build_candidates(existing, matches, statements)
    assert [row["status"] for row in rows] == [
        "needs_identity_review", "existing_genre", "new_genre"
    ]  # sorted by target QID Q100, Q88, Q99
    assert all(row["approved"] == "" for row in rows)
    assert rows[1]["relationship_type"] == "subgenre_of"

def test_relationship_discovery_resumes_from_checkpoint(tmp_path):
    from unittest.mock import patch

    from data_pipeline.runners.enrich_genre_ontology import (
        discover_relationships_resumable,
        save_checkpoint,
        load_checkpoint,
    )

    checkpoint_path = tmp_path / "checkpoint.json"

    existing_relationship = {
        "source_qid": "Q100",
        "target_qid": "Q200",
        "property_id": "P279",
    }

    save_checkpoint(checkpoint_path, {
        "completed_ids": ["Q100"],
        "relationships": [existing_relationship],
    })

    module = "data_pipeline.runners.enrich_genre_ontology"

    with patch(
        f"{module}.find_genre_relationships_by_wikidata_ids",
        return_value=[],
    ) as mock_discover:
        results = discover_relationships_resumable(
            ["Q100", "Q200"],
            checkpoint_path=checkpoint_path,
            batch_size=25,
        )

    mock_discover.assert_called_once_with(
        ["Q200"],
        batch_size=25,
    )

    assert results == [existing_relationship]

    checkpoint = load_checkpoint(checkpoint_path)

    assert set(checkpoint["completed_ids"]) == {
        "Q100", "Q200"
    }

def test_discovery_preserves_progress_after_failure(tmp_path):
    import pytest
    import requests
    from unittest.mock import patch

    from data_pipeline.runners.enrich_genre_ontology import (
        discover_relationships_resumable,
        load_checkpoint,
    )

    checkpoint_path = tmp_path / "checkpoint.json"

    relationship = {
        "source_qid": "Q100",
        "target_qid": "Q200",
        "property_id": "P279",
    }

    module = "data_pipeline.runners.enrich_genre_ontology"

    with (
        patch(
            f"{module}.find_genre_relationships_by_wikidata_ids",
            side_effect=[
                [relationship],
                requests.exceptions.HTTPError("502 Bad Gateway"),
            ],
        ),
        patch(f"{module}.time.sleep"),
    ):
        with pytest.raises(requests.exceptions.HTTPError):
            discover_relationships_resumable(
                ["Q100", "Q200"],
                checkpoint_path=checkpoint_path,
                batch_size=1,
            )

    checkpoint = load_checkpoint(checkpoint_path)

    assert checkpoint["completed_ids"] == ["Q100"]
    assert checkpoint["relationships"] == [relationship]
