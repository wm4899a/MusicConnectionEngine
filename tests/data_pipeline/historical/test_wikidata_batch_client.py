from unittest.mock import Mock

import pytest
import requests

from data_pipeline.clients import wikidata_client


@pytest.fixture
def mock_get(monkeypatch):
    mocked = Mock()

    monkeypatch.setattr(
        wikidata_client.requests,
        "get",
        mocked,
    )

    return mocked


@pytest.fixture
def mock_sleep(monkeypatch):
    mocked = Mock()

    monkeypatch.setattr(
        wikidata_client.time,
        "sleep",
        mocked,
    )

    return mocked


def make_response(data=None, status=200, headers=None):
    response = Mock()

    response.status_code = status
    response.headers = headers or {}
    response.json.return_value = data or {}

    if status >= 400:
        response.raise_for_status.side_effect = (
            requests.exceptions.HTTPError(
                f"HTTP {status}"
            )
        )

    return response


def test_empty_batch(mock_get):
    assert wikidata_client.get_entities_batch([]) == {
        "entities": {}
    }

    mock_get.assert_not_called()


def test_successful_batch(mock_get):
    expected = {
        "entities": {
            "Q60": {
                "id": "Q60",
                "labels": {
                    "en": {"value": "New York City"}
                },
                "claims": {},
            }
        }
    }

    mock_get.return_value = make_response(expected)

    result = wikidata_client.get_entities_batch(["Q60"])

    assert result == expected

    params = mock_get.call_args.kwargs["params"]

    assert params["ids"] == "Q60"
    assert params["props"] == "labels|descriptions|claims"
    assert params["maxlag"] == 5


def test_duplicate_ids_removed(mock_get):
    mock_get.return_value = make_response({
        "entities": {}
    })

    wikidata_client.get_entities_batch([
        "Q60", "Q60", "Q362"
    ])

    params = mock_get.call_args.kwargs["params"]

    assert params["ids"] == "Q60|Q362"


def test_maximum_batch_size(mock_get):
    qids = [f"Q{i}" for i in range(1, 51)]

    mock_get.return_value = make_response({
        "entities": {}
    })

    wikidata_client.get_entities_batch(qids)

    mock_get.assert_called_once()


def test_oversized_batch_rejected(mock_get):
    qids = [f"Q{i}" for i in range(1, 52)]

    with pytest.raises(ValueError, match="batch size"):
        wikidata_client.get_entities_batch(qids)

    mock_get.assert_not_called()


@pytest.mark.parametrize(
    "qid",
    ["INVALID", "P31", "Q0", "Q-1", "", None],
)
def test_invalid_identity_rejected(mock_get, qid):
    with pytest.raises(ValueError, match="identifier"):
        wikidata_client.get_entities_batch([qid])

    mock_get.assert_not_called()


def test_invalid_retry_count(mock_get):
    with pytest.raises(ValueError, match="Retry count"):
        wikidata_client.get_entities_batch(
            ["Q60"],
            max_retries=-1,
        )

    mock_get.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [429, 500, 502, 503, 504],
)
def test_retryable_http_errors(
    mock_get, mock_sleep, status
):
    mock_get.side_effect = [
        make_response(status=status),
        make_response({"entities": {}}),
    ]

    result = wikidata_client.get_entities_batch(["Q60"])

    assert result == {"entities": {}}
    assert mock_get.call_count == 2

    mock_sleep.assert_called_once()


def test_retry_after_respected(mock_get, mock_sleep):
    mock_get.side_effect = [
        make_response(
            status=429,
            headers={"Retry-After": "10"},
        ),
        make_response({"entities": {}}),
    ]

    wikidata_client.get_entities_batch(["Q60"])

    mock_sleep.assert_called_once_with(10)


@pytest.mark.parametrize(
    "error_type",
    [
        requests.exceptions.Timeout,
        requests.exceptions.ConnectionError,
    ],
)
def test_network_failure_retried(
    mock_get, mock_sleep, error_type
):
    mock_get.side_effect = [
        error_type("Temporary failure"),
        make_response({"entities": {}}),
    ]

    wikidata_client.get_entities_batch(["Q60"])

    assert mock_get.call_count == 2
    mock_sleep.assert_called_once()


@pytest.mark.parametrize(
    "error_code",
    ["maxlag", "ratelimited"],
)
def test_retryable_api_errors(
    mock_get, mock_sleep, error_code
):
    mock_get.side_effect = [
        make_response({
            "error": {"code": error_code}
        }),
        make_response({"entities": {}}),
    ]

    wikidata_client.get_entities_batch(["Q60"])

    assert mock_get.call_count == 2
    mock_sleep.assert_called_once()


def test_retry_exhaustion(mock_get, mock_sleep):
    mock_get.return_value = make_response(status=503)

    with pytest.raises(requests.exceptions.HTTPError):
        wikidata_client.get_entities_batch(
            ["Q60"],
            max_retries=2,
        )

    assert mock_get.call_count == 3
    assert mock_sleep.call_count == 2


def test_non_retryable_http_error(mock_get, mock_sleep):
    mock_get.return_value = make_response(status=400)

    with pytest.raises(requests.exceptions.HTTPError):
        wikidata_client.get_entities_batch(["Q60"])

    mock_get.assert_called_once()
    mock_sleep.assert_not_called()


def test_non_retryable_api_error(mock_get, mock_sleep):
    mock_get.return_value = make_response({
        "error": {"code": "invalid-parameter"}
    })

    with pytest.raises(RuntimeError, match="API error"):
        wikidata_client.get_entities_batch(["Q60"])

    mock_get.assert_called_once()
    mock_sleep.assert_not_called()


def test_invalid_response_structure(mock_get):
    mock_get.return_value = make_response({
        "unexpected": "response"
    })

    with pytest.raises(ValueError, match="entity response"):
        wikidata_client.get_entities_batch(["Q60"])