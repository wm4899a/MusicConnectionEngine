from data_pipeline.historical.classification import (
    extract_classification_ids,
    extract_entity_classification,
    resolve_entity_categories,
)


def make_claim(qid, rank="normal"):
    return {
        "rank": rank,
        "mainsnak": {
            "snaktype": "value",
            "datatype": "wikibase-item",
            "datavalue": {
                "value": {"id": qid},
            },
        },
    }


def test_extract_instance_of():
    entity = {
        "id": "Q100",
        "claims": {
            "P31": [make_claim("Q200")],
        },
    }

    result = extract_entity_classification(entity)

    assert result["wikidata_id"] == "Q100"
    assert result["instance_of"] == ["Q200"]
    assert result["subclass_of"] == []


def test_extract_subclass_of():
    entity = {
        "id": "Q100",
        "claims": {
            "P279": [make_claim("Q300")],
        },
    }

    result = extract_entity_classification(entity)

    assert result["instance_of"] == []
    assert result["subclass_of"] == ["Q300"]


def test_duplicate_classifications_removed():
    entity = {
        "claims": {
            "P31": [
                make_claim("Q200"),
                make_claim("Q200"),
                make_claim("Q300"),
            ],
        },
    }

    assert extract_classification_ids(
        entity, "P31"
    ) == ["Q200", "Q300"]


def test_deprecated_classification_excluded():
    entity = {
        "claims": {
            "P31": [
                make_claim("Q200", rank="deprecated"),
                make_claim("Q300"),
            ],
        },
    }

    assert extract_classification_ids(
        entity, "P31"
    ) == ["Q300"]


def test_preferred_classification_preserved():
    entity = {
        "claims": {
            "P31": [
                make_claim("Q200", rank="preferred"),
            ],
        },
    }

    assert extract_classification_ids(
        entity, "P31"
    ) == ["Q200"]


def test_empty_classification():
    result = extract_entity_classification({
        "id": "Q100",
        "claims": {},
    })

    assert result == {
        "wikidata_id": "Q100",
        "instance_of": [],
        "subclass_of": [],
    }


def test_direct_category_resolution():
    classification = {
        "instance_of": ["Q200"],
    }

    roots = {
        "historical_event": {"Q200"},
    }

    assert resolve_entity_categories(
        classification, roots
    ) == ["historical_event"]


def test_indirect_category_resolution():
    classification = {
        "instance_of": ["Q200"],
    }

    roots = {
        "historical_event": {"Q400"},
    }

    parents = {
        "Q200": ["Q300"],
        "Q300": ["Q400"],
    }

    assert resolve_entity_categories(
        classification, roots, parents
    ) == ["historical_event"]


def test_subclass_category_resolution():
    classification = {
        "subclass_of": ["Q200"],
    }

    roots = {
        "musical_movement": {"Q200"},
    }

    assert resolve_entity_categories(
        classification, roots
    ) == ["musical_movement"]


def test_multiple_category_resolution():
    classification = {
        "instance_of": ["Q200", "Q300"],
    }

    roots = {
        "historical_event": {"Q200"},
        "social_context": {"Q300"},
    }

    assert resolve_entity_categories(
        classification, roots
    ) == [
        "historical_event",
        "social_context",
    ]


def test_multiple_parent_branches():
    classification = {
        "instance_of": ["Q200"],
    }

    parents = {
        "Q200": ["Q300", "Q400"],
    }

    roots = {
        "musical_context": {"Q300"},
        "social_context": {"Q400"},
    }

    assert resolve_entity_categories(
        classification, roots, parents
    ) == [
        "musical_context",
        "social_context",
    ]


def test_classification_cycle_protection():
    classification = {
        "instance_of": ["Q200"],
    }

    parents = {
        "Q200": ["Q300"],
        "Q300": ["Q200"],
    }

    roots = {
        "historical_event": {"Q300"},
    }

    assert resolve_entity_categories(
        classification, roots, parents
    ) == ["historical_event"]


def test_unknown_classification():
    classification = {
        "instance_of": ["Q999"],
    }

    roots = {
        "historical_event": {"Q200"},
    }

    assert resolve_entity_categories(
        classification, roots
    ) == []


def test_missing_parent_information():
    classification = {
        "instance_of": ["Q200"],
    }

    roots = {
        "historical_event": {"Q400"},
    }

    parents = {
        "Q200": ["Q300"],
    }

    assert resolve_entity_categories(
        classification, roots, parents
    ) == []


def test_no_classification_categories():
    assert resolve_entity_categories(
        {}, {}
    ) == []

from data_pipeline.historical.classification import (
    refine_entity_categories,
)

from data_pipeline.historical.ontology import (
    CATEGORY_ROOTS,
)


def test_ontology_category_count():
    assert len(CATEGORY_ROOTS) == 29


def test_all_categories_have_roots():
    assert all(CATEGORY_ROOTS.values())


def test_music_technology_refinement():
    categories = [
        "music_technology",
        "musical_instrument",
    ]

    assert refine_entity_categories(categories) == [
        "music_technology",
    ]


def test_musical_group_event_refinement():
    categories = [
        "musical_group",
        "organization",
        "event",
    ]

    assert refine_entity_categories(categories) == [
        "musical_group",
        "organization",
    ]


def test_person_event_refinement():
    assert refine_entity_categories([
        "person",
        "event",
    ]) == ["person"]


def test_musical_event_preserved():
    assert refine_entity_categories([
        "event",
        "musical_event",
    ]) == [
        "event",
        "musical_event",
    ]


def test_historical_period_preserved():
    assert refine_entity_categories([
        "event",
        "historical_period",
    ]) == [
        "event",
        "historical_period",
    ]


def test_multiple_valid_categories_preserved():
    assert refine_entity_categories([
        "geographic_place",
        "political_entity",
    ]) == [
        "geographic_place",
        "political_entity",
    ]


def test_duplicate_categories_removed():
    assert refine_entity_categories([
        "person",
        "person",
    ]) == ["person"]


def test_empty_categories():
    assert refine_entity_categories([]) == []


def test_refinement_idempotency():
    categories = [
        "musical_group",
        "organization",
        "event",
    ]

    first = refine_entity_categories(categories)
    second = refine_entity_categories(first)

    assert first == second


def test_refinement_does_not_mutate_input():
    categories = {
        "musical_group",
        "event",
    }

    refine_entity_categories(categories)

    assert categories == {
        "musical_group",
        "event",
    }