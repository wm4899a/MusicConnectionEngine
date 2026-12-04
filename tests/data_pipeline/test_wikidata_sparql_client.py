import pytest
import requests

from unittest.mock import patch, Mock
from data_pipeline.clients.wikidata_sparql_client import (
    build_genre_identity_query,
    find_genres_by_musicbrainz_ids,
)


def test_build_genre_identity_query():
    musicbrainz_ids = [
        "7dc2b20f-3953-4874-b9bf-41b8ba06d20c",
        "54c01942-22fd-4184-9877-1db0089b18f1",
    ]

    query = build_genre_identity_query(musicbrainz_ids)

    assert "7dc2b20f-3953-4874-b9bf-41b8ba06d20c" in query
    assert "54c01942-22fd-4184-9877-1db0089b18f1" in query
    assert "wdt:P8052" in query
    assert "SELECT ?genre ?mbid" in query
    assert "SERVICE wikibase:label" not in query

def test_find_genres_by_musicbrainz_ids():
    mbid = "7dc2b20f-3953-4874-b9bf-41b8ba06d20c"

    mock_response = Mock()
    mock_response.json.return_value = {
        "results": {
            "bindings": [
                {
                    "mbid": {"value": mbid},
                    "genre": {
                        "value": "http://www.wikidata.org/entity/Q221772"
                    },
                    "genreLabel": {"value": "acid jazz"},
                }
            ]
        }
    }

    with patch(
        "data_pipeline.clients.wikidata_sparql_client.requests.get",
        return_value=mock_response,
    ) as mock_get:
        results = find_genres_by_musicbrainz_ids([mbid])

    assert results == {
        mbid: [
            {
                "wikidata_id": "Q221772",
                "label": "acid jazz",
            }
        ]
    }
    mock_get.assert_called_once()

def test_find_genres_batch_processing():
    """Verify identifiers are divided into separate batches."""
    mbids = ["genre-1", "genre-2", "genre-3"]

    mock_response = Mock()
    mock_response.json.return_value = {
        "results": {"bindings": []}
    }

    with patch(
        "data_pipeline.clients.wikidata_sparql_client.requests.get",
        return_value=mock_response,
    ) as mock_get, patch(
        "data_pipeline.clients.wikidata_sparql_client.time.sleep"
    ) as mock_sleep:

        results = find_genres_by_musicbrainz_ids(
            mbids,
            batch_size=2,
        )

    assert results == {}
    assert mock_get.call_count == 2
    mock_sleep.assert_called_once_with(1.0)


def test_find_genres_removes_duplicate_identifiers():
    """Verify duplicate MusicBrainz IDs are not queried twice."""
    mbid = "7dc2b20f-3953-4874-b9bf-41b8ba06d20c"

    mock_response = Mock()
    mock_response.json.return_value = {
        "results": {"bindings": []}
    }

    with patch(
        "data_pipeline.clients.wikidata_sparql_client.requests.get",
        return_value=mock_response,
    ) as mock_get:

        results = find_genres_by_musicbrainz_ids([
            mbid,
            mbid,
            mbid,
        ])

    assert results == {}
    mock_get.assert_called_once()

    query = mock_get.call_args.kwargs["params"]["query"]
    assert query.count(f'"{mbid}"') == 1


def test_find_genres_empty_input():
    """Verify empty input does not trigger an API request."""
    with patch(
        "data_pipeline.clients.wikidata_sparql_client.requests.get"
    ) as mock_get:

        results = find_genres_by_musicbrainz_ids([])

    assert results == {}
    mock_get.assert_not_called()


def test_find_genres_http_error():
    """Verify HTTP failures are propagated to the caller."""
    mbid = "7dc2b20f-3953-4874-b9bf-41b8ba06d20c"

    mock_response = Mock()
    mock_response.raise_for_status.side_effect = (
        requests.exceptions.HTTPError("503 Service Unavailable")
    )

    with patch(
        "data_pipeline.clients.wikidata_sparql_client.requests.get",
        return_value=mock_response,
    ):

        with pytest.raises(requests.exceptions.HTTPError):
            find_genres_by_musicbrainz_ids([mbid])

def test_sparql_retries_temporary_server_error():
    import requests
    from unittest.mock import Mock, patch

    from data_pipeline.clients.wikidata_sparql_client import (
        execute_sparql_query,
    )

    failed_response = Mock()
    failed_response.status_code = 502
    failed_response.raise_for_status.side_effect = (
        requests.exceptions.HTTPError(
            response=failed_response
        )
    )

    successful_response = Mock()
    successful_response.json.return_value = {
        "results": {"bindings": []}
    }

    module = "data_pipeline.clients.wikidata_sparql_client"

    with (
        patch(
            f"{module}.requests.get",
            side_effect=[failed_response, successful_response],
        ) as mock_get,
        patch(f"{module}.time.sleep") as mock_sleep,
    ):
        result = execute_sparql_query("SELECT * WHERE {}")

    assert result == []
    assert mock_get.call_count == 2
    mock_sleep.assert_called_once_with(2)

def test_sparql_respects_retry_after():
    import requests
    from unittest.mock import Mock, patch

    from data_pipeline.clients.wikidata_sparql_client import (
        execute_sparql_query,
    )

    failed_response = Mock()
    failed_response.status_code = 429
    failed_response.headers = {"Retry-After": "15"}
    failed_response.raise_for_status.side_effect = (
        requests.exceptions.HTTPError(
            response=failed_response
        )
    )

    successful_response = Mock()
    successful_response.json.return_value = {
        "results": {"bindings": []}
    }

    module = "data_pipeline.clients.wikidata_sparql_client"

    with (
        patch(
            f"{module}.requests.get",
            side_effect=[failed_response, successful_response],
        ) as mock_get,
        patch(f"{module}.time.sleep") as mock_sleep,
    ):
        result = execute_sparql_query("SELECT * WHERE {}")

    assert result == []
    assert mock_get.call_count == 2
    mock_sleep.assert_called_once_with(15)
