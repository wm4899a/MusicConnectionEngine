import pytest

from data_pipeline.historical.properties import (
    ARTIST_ENTITY_PROPERTIES,
    ARTIST_TEMPORAL_PROPERTIES,
    ADDITIONAL_ARTIST_ENTITY_PROPERTIES,
    ADDITIONAL_PROPERTY_CATEGORIES,
    PROPERTY_CATEGORIES,
    get_property_category,
)


@pytest.mark.parametrize(
    "property_name",
    sorted(ARTIST_ENTITY_PROPERTIES),
)
def test_all_entity_properties_categorized(property_name):
    assert get_property_category(property_name) is not None


@pytest.mark.parametrize(
    "property_name,expected",
    sorted(ADDITIONAL_PROPERTY_CATEGORIES.items()),
)
def test_additional_property_category(
    property_name,
    expected,
):
    assert get_property_category(property_name) == expected


def test_category_configuration_structure():
    assert all(
        isinstance(properties, frozenset)
        for properties in PROPERTY_CATEGORIES.values()
    )


def test_each_property_has_exactly_one_category():
    for property_name in ARTIST_ENTITY_PROPERTIES:

        matches = [
            category
            for category, properties
            in PROPERTY_CATEGORIES.items()
            if property_name in properties
        ]

        assert len(matches) == 1


def test_no_unknown_categorized_properties():
    categorized = set().union(
        *PROPERTY_CATEGORIES.values()
    )

    assert categorized == set(ARTIST_ENTITY_PROPERTIES)


def test_unique_entity_property_ids():
    property_ids = list(
        ARTIST_ENTITY_PROPERTIES.values()
    )

    assert len(property_ids) == len(set(property_ids))


def test_unique_temporal_property_ids():
    property_ids = list(
        ARTIST_TEMPORAL_PROPERTIES.values()
    )

    assert len(property_ids) == len(set(property_ids))


def test_entity_temporal_properties_do_not_overlap():
    assert not (
        set(ARTIST_ENTITY_PROPERTIES.values())
        & set(ARTIST_TEMPORAL_PROPERTIES.values())
    )


def test_additional_property_configuration_complete():
    assert set(ADDITIONAL_ARTIST_ENTITY_PROPERTIES) == (
        set(ADDITIONAL_PROPERTY_CATEGORIES)
    )


def test_unknown_property_returns_none():
    assert get_property_category(
        "unknown_property"
    ) is None