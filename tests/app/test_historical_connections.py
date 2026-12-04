from unittest.mock import MagicMock, patch

from app.historical_connections import (
    get_shared_historical_facts,
    classify_historical_connection,
    group_historical_connections,
    get_historical_connections,
    get_artist_id,
)


def test_get_shared_historical_facts():
    cursor = MagicMock()

    cursor.fetchall.return_value = [
        ("genre", "genre", "Q37073", "pop music"),
        (
            "occupation",
            "occupation",
            "Q1021386",
            "civil rights advocate",
        ),
        ("birthplace", "deathplace", "Q60", "New York City"),
    ]

    connection = MagicMock()
    connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

    with patch(
        "app.historical_connections.get_connection",
        return_value=connection,
    ):
        result = get_shared_historical_facts(12, 42)

    assert result == [
        {
            "source_property": "genre",
            "target_property": "genre",
            "wikidata_id": "Q37073",
            "label": "pop music",
        },
        {
            "source_property": "occupation",
            "target_property": "occupation",
            "wikidata_id": "Q1021386",
            "label": "civil rights advocate",
        },
        {
            "source_property": "birthplace",
            "target_property": "deathplace",
            "wikidata_id": "Q60",
            "label": "New York City",
        },
    ]

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (12, 42)


def test_get_shared_historical_facts_returns_empty_list():
    cursor = MagicMock()
    cursor.fetchall.return_value = []

    connection = MagicMock()
    connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

    with patch(
        "app.historical_connections.get_connection",
        return_value=connection,
    ):
        result = get_shared_historical_facts(12, 999)

    assert result == []


# Relationship categories used by the Historical Explorer.
GEOGRAPHICAL_PROPERTIES = {
    "birthplace",
    "deathplace",
    "residence",
    "citizenship",
}

MUSICAL_PROPERTIES = {
    "genre",
    "instrument",
    "influenced_by",
}

# Wikidata identifiers for historically relevant roles.
SOCIAL_HISTORY_ENTITIES = {
    "Q1021386",  # Civil rights advocate
}


def classify_historical_connection(fact):
    """
    Classify a shared Wikidata entity.

    Classification describes the shared attribute,
    not evidence of direct collaboration or influence.
    """
    source = fact["source_property"]
    target = fact["target_property"]
    entity_id = fact["wikidata_id"]

    if entity_id in SOCIAL_HISTORY_ENTITIES:
        return "historical_social"

    if source in GEOGRAPHICAL_PROPERTIES or target in GEOGRAPHICAL_PROPERTIES:
        return "geographical"

    if source in MUSICAL_PROPERTIES or target in MUSICAL_PROPERTIES:
        return "musical"

    return "professional"


def group_historical_connections(facts):
    """
    Organize shared facts into explainable categories.
    """
    groups = {
        "historical_social": [],
        "musical": [],
        "geographical": [],
        "professional": [],
    }

    for fact in facts:
        category = classify_historical_connection(fact)
        groups[category].append(fact)

    return groups

def test_classify_historical_connections():
    examples = [
        ("Q1021386", "occupation", "occupation", "historical_social"),
        ("Q37073", "genre", "genre", "musical"),
        ("Q60", "birthplace", "deathplace", "geographical"),
        ("Q177220", "occupation", "occupation", "professional"),
    ]

    for entity_id, source, target, expected in examples:
        fact = {
            "wikidata_id": entity_id,
            "source_property": source,
            "target_property": target,
            "label": "Example",
        }

        assert classify_historical_connection(fact) == expected


def test_group_historical_connections():
    facts = [
        {
            "wikidata_id": "Q1021386",
            "label": "civil rights advocate",
            "source_property": "occupation",
            "target_property": "occupation",
        },
        {
            "wikidata_id": "Q37073",
            "label": "pop music",
            "source_property": "genre",
            "target_property": "genre",
        },
        {
            "wikidata_id": "Q60",
            "label": "New York City",
            "source_property": "birthplace",
            "target_property": "deathplace",
        },
        {
            "wikidata_id": "Q177220",
            "label": "singer",
            "source_property": "occupation",
            "target_property": "occupation",
        },
    ]

    groups = group_historical_connections(facts)

    assert len(groups["historical_social"]) == 1
    assert len(groups["musical"]) == 1
    assert len(groups["geographical"]) == 1
    assert len(groups["professional"]) == 1

    assert groups["historical_social"][0]["label"] == "civil rights advocate"
    assert groups["musical"][0]["label"] == "pop music"
    assert groups["geographical"][0]["label"] == "New York City"
    assert groups["professional"][0]["label"] == "singer"

def test_get_historical_connections():
    facts = [
        {
            "wikidata_id": "Q1021386",
            "label": "civil rights advocate",
            "source_property": "occupation",
            "target_property": "occupation",
        },
        {
            "wikidata_id": "Q37073",
            "label": "pop music",
            "source_property": "genre",
            "target_property": "genre",
        },
    ]

    with patch(
        "app.historical_connections.get_shared_historical_facts",
        return_value=facts,
    ) as mock_retrieval:
        result = get_historical_connections(12, 42)

    mock_retrieval.assert_called_once_with(12, 42)

    assert result["source_artist_id"] == 12
    assert result["target_artist_id"] == 42
    assert result["total_shared_facts"] == 2

    assert len(result["connections"]["historical_social"]) == 1
    assert len(result["connections"]["musical"]) == 1
    assert result["connections"]["geographical"] == []
    assert result["connections"]["professional"] == []

def test_get_artist_id_found():
    cursor = MagicMock()
    cursor.fetchone.return_value = (42,)

    connection = MagicMock()
    connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

    with patch(
        "app.historical_connections.get_connection",
        return_value=connection,
    ):
        result = get_artist_id("Harry Belafonte")

    assert result == 42
    assert cursor.execute.call_args.args[1] == ("Harry Belafonte",)


def test_get_artist_id_not_found():
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    connection = MagicMock()
    connection.__enter__.return_value.cursor.return_value.__enter__.return_value = cursor

    with patch(
        "app.historical_connections.get_connection",
        return_value=connection,
    ):
        result = get_artist_id("Unknown Artist")

    assert result is None
