import pytest

from data_pipeline.historical.import_conditions import (
    validate_ontology,
    load_manifests,
    merge_records,
    read_manifest,
    CONDITION_FIELDS,
)


def condition(key, **overrides):
    return {
        "condition_key": key,
        "label": key,
        "definition": f"Definition of {key}",
        "ontology_version": "1.0",
        **overrides,
    }


def relationship(child, parent, **overrides):
    return {
        "child_condition_key": child,
        "parent_condition_key": parent,
        "relationship_type": "is_a",
        "rationale": "Test relationship",
        **overrides,
    }


def test_valid_ontology():
    graph = validate_ontology(
        [condition("a"), condition("b")],
        [relationship("a", "b")],
    )

    assert graph == {"a": {"b"}, "b": set()}


def test_multiple_parents():
    graph = validate_ontology(
        [condition("a"), condition("b"), condition("c")],
        [
            relationship("a", "b"),
            relationship("a", "c"),
        ],
    )

    assert graph["a"] == {"b", "c"}


def test_duplicate_condition():
    with pytest.raises(ValueError, match="Duplicate condition"):
        validate_ontology(
            [condition("a"), condition("a")], []
        )


def test_invalid_condition_key():
    with pytest.raises(ValueError, match="Invalid condition key"):
        validate_ontology([condition("Invalid Key")], [])


def test_empty_definition():
    with pytest.raises(ValueError, match="Empty condition"):
        validate_ontology(
            [condition("a", definition="")], []
        )


def test_unknown_endpoint():
    with pytest.raises(ValueError, match="Unknown relationship"):
        validate_ontology(
            [condition("a")],
            [relationship("a", "missing")],
        )


def test_self_reference():
    with pytest.raises(ValueError, match="Self-referencing"):
        validate_ontology(
            [condition("a")],
            [relationship("a", "a")],
        )


def test_duplicate_relationship():
    with pytest.raises(ValueError, match="Duplicate condition relationship"):
        validate_ontology(
            [condition("a"), condition("b")],
            [
                relationship("a", "b"),
                relationship("a", "b"),
            ],
        )


def test_rejects_cycle():
    with pytest.raises(ValueError, match="contains a cycle"):
        validate_ontology(
            [
                condition("a"),
                condition("b"),
                condition("c"),
            ],
            [
                relationship("a", "b"),
                relationship("b", "c"),
                relationship("c", "a"),
            ],
        )


def test_unsupported_relationship():
    with pytest.raises(ValueError, match="Unsupported relationship"):
        validate_ontology(
            [condition("a"), condition("b")],
            [
                relationship(
                    "a", "b",
                    relationship_type="related_to",
                )
            ],
        )


def test_empty_relationship_rationale():
    with pytest.raises(ValueError, match="Missing relationship rationale"):
        validate_ontology(
            [condition("a"), condition("b")],
            [relationship("a", "b", rationale="")],
        )


def test_idempotent_merge():
    existing = [condition("a")]

    combined, additions = merge_records(
        existing,
        [condition("a")],
        ("condition_key",),
    )

    assert combined == existing
    assert additions == []


def test_merge_preserves_existing_conditions():
    combined, additions = merge_records(
        [condition("a")],
        [condition("b")],
        ("condition_key",),
    )

    assert combined == [condition("a"), condition("b")]
    assert additions == [condition("b")]


def test_merge_rejects_definition_changes():
    with pytest.raises(ValueError, match="Existing ontology record differs"):
        merge_records(
            [condition("a")],
            [condition("a", definition="Changed")],
            ("condition_key",),
        )


def test_cycle_across_existing_and_incoming_relationships():
    existing = [relationship("a", "b")]
    incoming = [relationship("b", "a")]

    combined, _ = merge_records(
        existing,
        incoming,
        (
            "child_condition_key",
            "parent_condition_key",
            "relationship_type",
        ),
    )

    with pytest.raises(ValueError, match="contains a cycle"):
        validate_ontology(
            [condition("a"), condition("b")],
            combined,
        )


def test_invalid_manifest_header(tmp_path):
    path = tmp_path / "invalid.csv"
    path.write_text("incorrect,header\n")

    with pytest.raises(ValueError, match="Invalid CSV header"):
        read_manifest(path, CONDITION_FIELDS)


def test_project_manifests():
    conditions, relationships = load_manifests()

    assert len(conditions) >= 43
    assert len(relationships) >= 9

    graph = validate_ontology(
        conditions, relationships
    )

    assert "institutionalized_discrimination" in graph[
        "institutionalized_racial_segregation"
    ]
