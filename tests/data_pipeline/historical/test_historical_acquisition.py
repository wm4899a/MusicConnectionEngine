from unittest.mock import Mock

import pytest

from data_pipeline.historical import acquisition


# Multilingual metadata selection


def test_english_label_preferred():
    values = {
        "fr": {"value": "Londres"},
        "en": {"value": "London"},
    }

    assert acquisition.select_localized_text(values) == "London"


def test_multilingual_fallback():
    values = {
        "mul": {"value": "Example"},
        "fr": {"value": "Exemple"},
    }

    assert acquisition.select_localized_text(values) == "Example"


def test_french_fallback():
    values = {
        "fr": {"value": "Paris"},
        "de": {"value": "Paris"},
    }

    assert acquisition.select_localized_text(values) == "Paris"


def test_other_language_fallback():
    values = {
        "es": {"value": "Ciudad de México"},
    }

    assert acquisition.select_localized_text(values) == (
        "Ciudad de México"
    )


def test_empty_localized_values():
    assert acquisition.select_localized_text({}) is None


def test_blank_localized_values():
    values = {
        "en": {"value": "   "},
        "fr": {"value": ""},
    }

    assert acquisition.select_localized_text(values) is None


# Entity response classification


def test_successful_entity_response():
    entity = {
        "id": "Q60",
        "claims": {},
    }

    assert acquisition.classify_entity_response(
        "Q60", entity
    ) == ("success", None)


def test_missing_entity_response():
    entity = {
        "id": "Q60",
        "missing": "",
    }

    assert acquisition.classify_entity_response(
        "Q60", entity
    ) == ("missing", None)


def test_redirected_entity_response():
    entity = {
        "id": "Q84",
        "claims": {},
    }

    assert acquisition.classify_entity_response(
        "Q60", entity
    ) == ("redirected", "Q84")


@pytest.mark.parametrize(
    "entity",
    [
        None,
        {},
        {"claims": {}},
        {"id": "Q60"},
        {"id": "Q60", "claims": []},
    ],
)
def test_incomplete_entity_response(entity):
    assert acquisition.classify_entity_response(
        "Q60", entity
    ) == ("failed", None)


# Pending entity selection


@pytest.mark.parametrize("limit", [0, -1, 51])
def test_invalid_batch_size(limit):
    cur = Mock()

    with pytest.raises(ValueError, match="Batch size"):
        acquisition.load_pending_entities(
            cur,
            limit=limit,
        )

    cur.execute.assert_not_called()


def test_pending_entity_selection():
    cur = Mock()
    cur.fetchall.return_value = [(1, "Q60")]

    result = acquisition.load_pending_entities(cur)

    assert result == [(1, "Q60")]
    assert cur.execute.call_args.args[1] == (
        "pending", 50
    )


def test_failed_entity_selection():
    cur = Mock()
    cur.fetchall.return_value = [(1, "Q60")]

    acquisition.load_pending_entities(
        cur,
        retry_failed=True,
    )

    assert cur.execute.call_args.args[1] == (
        "failed", 50
    )


# Batch acquisition coordination


@pytest.fixture
def acquisition_mocks(monkeypatch):
    fetch = Mock()
    persist = Mock()
    update = Mock()

    monkeypatch.setattr(
        acquisition,
        "get_entities_batch",
        fetch,
    )

    monkeypatch.setattr(
        acquisition,
        "persist_acquired_entity",
        persist,
    )

    monkeypatch.setattr(
        acquisition,
        "update_acquisition_status",
        update,
    )

    return fetch, persist, update


def test_empty_acquisition_batch(acquisition_mocks):
    fetch, persist, update = acquisition_mocks

    result = acquisition.acquire_entity_batch(
        Mock(), []
    )

    assert result["requested"] == 0

    fetch.assert_not_called()
    persist.assert_not_called()
    update.assert_not_called()


def test_successful_acquisition_batch(acquisition_mocks):
    fetch, persist, update = acquisition_mocks

    entity = {
        "id": "Q60",
        "claims": {},
    }

    fetch.return_value = {
        "entities": {"Q60": entity}
    }

    cur = Mock()

    result = acquisition.acquire_entity_batch(
        cur, [(1, "Q60")]
    )

    assert result == {
        "requested": 1,
        "success": 1,
        "missing": 0,
        "redirected": 0,
        "failed": 0,
    }

    persist.assert_called_once_with(
        cur, 1, "Q60", entity
    )

    update.assert_called_once()


def test_mixed_acquisition_batch(acquisition_mocks):
    fetch, persist, update = acquisition_mocks

    fetch.return_value = {
        "entities": {
            "Q60": {
                "id": "Q60",
                "claims": {},
            },
            "Q84": {
                "id": "Q84",
                "missing": "",
            },
            "Q90": {
                "id": "Q100",
                "claims": {},
            },
        }
    }

    result = acquisition.acquire_entity_batch(
        Mock(),
        [
            (1, "Q60"),
            (2, "Q84"),
            (3, "Q90"),
            (4, "Q362"),
        ],
    )

    assert result == {
        "requested": 4,
        "success": 1,
        "missing": 1,
        "redirected": 1,
        "failed": 1,
    }

    assert persist.call_count == 1
    assert update.call_count == 4


def test_network_failure_recorded(acquisition_mocks):
    fetch, persist, update = acquisition_mocks

    fetch.side_effect = RuntimeError(
        "Temporary API failure"
    )

    result = acquisition.acquire_entity_batch(
        Mock(),
        [(1, "Q60"), (2, "Q84")],
    )

    assert result["requested"] == 2
    assert result["failed"] == 2
    assert result["success"] == 0

    persist.assert_not_called()

    assert update.call_count == 2


def test_persistence_failure_propagates(acquisition_mocks):
    fetch, persist, update = acquisition_mocks

    fetch.return_value = {
        "entities": {
            "Q60": {
                "id": "Q60",
                "claims": {},
            }
        }
    }

    persist.side_effect = RuntimeError(
        "Database failure"
    )

    with pytest.raises(RuntimeError, match="Database failure"):
        acquisition.acquire_entity_batch(
            Mock(), [(1, "Q60")]
        )

    update.assert_not_called()