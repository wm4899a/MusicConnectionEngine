from data_pipeline.artists.artist_facts import (
    extract_artist_facts,
    load_existing_fact_labels,
    resolve_fact_labels,
    save_fact_labels,
    load_artist_fact_sources,
)
from unittest.mock import MagicMock, patch, call
import requests


def make_claim(entity_id, rank="normal"):
    return {
        "rank": rank,
        "mainsnak": {
            "snaktype": "value",
            "datavalue": {
                "value": {"id": entity_id}
            }
        }
    }

def test_extract_multiple_fact_types():
    raw_data = {
        "entities": {
            "Q123": {
                "claims": {
                    "P136": [make_claim("Q1")],
                    "P1303": [make_claim("Q2")],
                    "P27": [make_claim("Q3")]
                }
            }
        }
    }

    facts = extract_artist_facts(raw_data, "Q123")

    assert facts == [
        {"property_name": "genre", "value_wikidata_id": "Q1"},
        {"property_name": "instrument", "value_wikidata_id": "Q2"},
        {"property_name": "citizenship", "value_wikidata_id": "Q3"},
    ]


def test_missing_artist_returns_empty():
    assert extract_artist_facts({"entities": {}}, "Q123") == []


def test_excludes_deprecated_facts():
    raw_data = {
        "entities": {
            "Q123": {
                "claims": {
                    "P136": [
                        make_claim("Q1"),
                        make_claim("Q2", rank="deprecated"),
                    ]
                }
            }
        }
    }

    facts = extract_artist_facts(raw_data, "Q123")

    assert facts == [
        {"property_name": "genre", "value_wikidata_id": "Q1"}
    ]

def test_load_existing_fact_labels():
    connection = MagicMock()
    conn = connection.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value

    cursor.fetchall.return_value = [
        ("Q177220", "singer"),
        ("Q6607", "guitar"),
        ("Q145", "United Kingdom"),
    ]

    with patch(
        "data_pipeline.artists.artist_facts.get_connection",
        return_value=connection,
    ):
        labels = load_existing_fact_labels()

    assert labels == {
        "Q177220": "singer",
        "Q6607": "guitar",
        "Q145": "United Kingdom",
    }

    cursor.execute.assert_called_once()

def test_resolve_fact_labels_uses_cache():
    cached = {
        "Q177220": "singer",
        "Q6607": "guitar",
    }

    with patch(
        "data_pipeline.artists.artist_facts.get_entity_labels"
    ) as mock_fetch:
        labels = resolve_fact_labels(
            ["Q177220", "Q6607"],
            cached_labels=cached,
        )

    assert labels == cached
    mock_fetch.assert_not_called()


def test_resolve_fact_labels_fetches_only_missing():
    cached = {
        "Q177220": "singer",
    }

    with patch(
        "data_pipeline.artists.artist_facts.get_entity_labels",
        return_value={
            "Q6607": "guitar",
            "Q145": "United Kingdom",
        },
    ) as mock_fetch:
        labels = resolve_fact_labels(
            ["Q177220", "Q6607", "Q145", "Q6607"],
            cached_labels=cached,
        )

    assert labels == {
        "Q177220": "singer",
        "Q6607": "guitar",
        "Q145": "United Kingdom",
    }

    mock_fetch.assert_called_once_with(["Q6607", "Q145"])

def test_save_fact_labels():
    connection = MagicMock()
    conn = connection.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value

    labels = {
        "Q177220": "singer",
        "Q6607": "guitar",
        "Q999": "Unknown",
        "Q888": "",
    }

    with patch(
        "data_pipeline.artists.artist_facts.get_connection",
        return_value=connection,
    ):
        saved = save_fact_labels(labels)

    expected_rows = [
        ("Q177220", "en", "singer"),
        ("Q6607", "en", "guitar"),
    ]

    assert saved == 2

    cursor.executemany.assert_called_once()
    query, rows = cursor.executemany.call_args.args

    assert "ON CONFLICT" in query
    assert rows == expected_rows

    conn.commit.assert_called_once()

def test_load_artist_fact_sources():
    connection = MagicMock()
    conn = connection.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value

    sample_records = [
        (70, "Brian Eno", "Q569003", {"entities": {}}),
        (1, "Betty Davis", "Q123", {"entities": {}}),
    ]

    cursor.fetchall.return_value = sample_records

    with patch(
        "data_pipeline.artists.artist_facts.get_connection",
        return_value=connection,
    ):
        records = load_artist_fact_sources(limit=2)

    assert records == sample_records

    cursor.execute.assert_called_once()
    query, params = cursor.execute.call_args.args

    assert "DISTINCT ON (a.artist_id)" in query
    assert "sr.external_id = a.wikidata_id" in query
    assert "sr.retrieved_at DESC" in query
    assert params == (0, 2)

def test_resolve_fact_labels_retries_after_timeout():
    with (
        patch(
            "data_pipeline.artists.artist_facts.get_entity_labels",
            side_effect=[
                requests.Timeout("Wikidata timed out"),
                {"Q123": "Jazz"},
            ],
        ) as mock_fetch,
        patch(
            "data_pipeline.artists.artist_facts.save_fact_labels",
        ) as mock_save,
        patch(
            "data_pipeline.artists.artist_facts.time.sleep",
        ) as mock_sleep,
    ):
        labels = resolve_fact_labels(["Q123"], cached_labels={})

    assert labels == {"Q123": "Jazz"}
    assert mock_fetch.call_count == 2
    mock_sleep.assert_called_once_with(1)
    mock_save.assert_called_once_with({"Q123": "Jazz"})