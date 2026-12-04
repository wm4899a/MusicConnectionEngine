from data_pipeline.historical.geographical_recovery import (
    recover_administrative_entities,
)


def relationship(source, target, **overrides):
    return {
        "source_entity_id": source,
        "target_entity_id": target,
        "relationship_type": "administrative_location",
        "statement_rank": "normal",
        "qualifiers": {},
        **overrides,
    }


def test_recovers_administrative_ancestor():
    assert recover_administrative_entities(
        [relationship(1, 2)], {1}
    ) == {1, 2}


def test_recovers_multiple_ancestral_levels():
    assert recover_administrative_entities(
        [
            relationship(1, 2),
            relationship(2, 3),
            relationship(3, 4),
        ],
        {1},
    ) == {1, 2, 3, 4}


def test_does_not_promote_unrelated_sources():
    assert recover_administrative_entities(
        [relationship(2, 1)], {1}
    ) == {1}


def test_does_not_promote_unreachable_entities():
    assert recover_administrative_entities(
        [relationship(2, 3)], {1}
    ) == {1}


def test_excludes_contradictory_classifications():
    assert recover_administrative_entities(
        [
            relationship(1, 2),
            relationship(2, 3),
        ],
        {1},
        excluded_ids={2},
    ) == {1}


def test_handles_cycles():
    assert recover_administrative_entities(
        [
            relationship(1, 2),
            relationship(2, 1),
        ],
        {1},
    ) == {1, 2}


def test_ignores_deprecated_statements():
    assert recover_administrative_entities(
        [
            relationship(
                1, 2, statement_rank="deprecated"
            )
        ],
        {1},
    ) == {1}


def test_ignores_partial_containment():
    assert recover_administrative_entities(
        [
            relationship(
                1, 2, qualifiers={"P518": []}
            )
        ],
        {1},
    ) == {1}


def test_ignores_country_relationships():
    assert recover_administrative_entities(
        [
            relationship(
                1, 2, relationship_type="country"
            )
        ],
        {1},
    ) == {1}


def test_preserves_input_classifications():
    original = {1}

    recover_administrative_entities(
        [relationship(1, 2)], original
    )

    assert original == {1}


def test_empty_relationships():
    assert recover_administrative_entities(
        [], {1, 2}
    ) == {1, 2}
