from unittest.mock import MagicMock, patch

from data_pipeline.runners.import_local_artist_facts import (
    save_artist_facts,
    import_local_artist_facts,
)


def test_save_artist_facts():
    connection = MagicMock()
    conn = connection.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value

    facts = [
        {"property_name": "genre", "value_wikidata_id": "Q131272"},
        {"property_name": "instrument", "value_wikidata_id": "Q17172850"},
        {"property_name": "occupation", "value_wikidata_id": "Q999"},
    ]

    labels = {
        "Q131272": "soul",
        "Q17172850": "voice",
        # Q999 intentionally has no resolved label.
    }

    cursor.rowcount = 1

    with patch(
        "data_pipeline.runners.import_local_artist_facts.get_connection",
        return_value=connection,
    ):
        submitted = save_artist_facts(
            artist_id=1,
            facts=facts,
            labels=labels,
        )

    expected_rows = [
        (1, "genre", "Q131272", "soul"),
        (1, "instrument", "Q17172850", "voice"),
    ]

    assert submitted == 2

    assert cursor.execute.call_count == 2

    actual_rows = [
        call.args[1]
        for call in cursor.execute.call_args_list
    ]

    assert actual_rows == expected_rows

    for call in cursor.execute.call_args_list:
        assert "ON CONFLICT" in call.args[0]

    conn.commit.assert_called_once()

def test_save_artist_facts_skips_duplicates():
    connection = MagicMock()
    conn = connection.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value

    facts = [
        {"property_name": "genre", "value_wikidata_id": "Q131272"},
        {"property_name": "instrument", "value_wikidata_id": "Q17172850"},
    ]

    labels = {
        "Q131272": "soul",
        "Q17172850": "voice",
    }

    # First INSERT succeeds; second is skipped as a duplicate.
    cursor.rowcount = 0
    cursor.execute.side_effect = [
        None,
        None,
    ]

    with patch(
        "data_pipeline.runners.import_local_artist_facts.get_connection",
        return_value=connection,
    ):
        inserted = save_artist_facts(
            artist_id=1,
            facts=facts,
            labels=labels,
        )

    assert inserted == 0
    assert cursor.execute.call_count == 2
    conn.commit.assert_called_once()

def test_import_resolves_missing_labels():
    records = [
        (
            1,
            "Betty Davis",
            "Q123",
            {
                "entities": {
                    "Q123": {
                        "claims": {}
                    }
                }
            },
        )
    ]

    facts = [
        {
            "property_name": "genre",
            "value_wikidata_id": "Q131272",
        }
    ]

    with (
        patch(
            "data_pipeline.runners.import_local_artist_facts.load_artist_fact_sources",
            return_value=records,
        ),
        patch(
            "data_pipeline.runners.import_local_artist_facts.extract_artist_facts",
            return_value=facts,
        ),
        patch(
            "data_pipeline.runners.import_local_artist_facts.load_existing_fact_labels",
            return_value={},
        ),
        patch(
            "data_pipeline.runners.import_local_artist_facts.resolve_fact_labels",
            return_value={"Q131272": "soul"},
        ) as mock_resolve,
        patch(
            "data_pipeline.runners.import_local_artist_facts.save_artist_facts",
            return_value=1,
        ) as mock_save,
    ):
        result = import_local_artist_facts(
            limit=1,
            dry_run=False,
        )

    mock_resolve.assert_called_once_with(
        ["Q131272"],
        cached_labels={},
    )

    mock_save.assert_called_once_with(
        artist_id=1,
        facts=facts,
        labels={"Q131272": "soul"},
    )

    assert result["facts_unresolved"] == 0
    assert result["facts_inserted"] == 1
    assert result["last_artist_id"] == 1