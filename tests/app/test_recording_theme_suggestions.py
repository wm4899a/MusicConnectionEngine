from app.recording_details import select_concept_suggestions


def test_ranked_concept_suggestions():
    matches = [
        {"concept_id": concept, "status": "suggestion"}
        for concept in (
            "romantic_love",
            "separation",
            "remembrance",
            "friendship",
        )
    ]

    results = select_concept_suggestions(matches)

    assert len(results) == 3

    assert [
        row["concept_id"] for row in results
    ] == [
        "romantic_love",
        "separation",
        "remembrance",
    ]


def test_missing_suggestions():
    assert select_concept_suggestions(None) == []
    assert select_concept_suggestions([]) == []


def test_duplicate_and_invalid_concepts():
    matches = [
        {"concept_id": "unknown", "status": "suggestion"},
        {"concept_id": "friendship", "status": "suggestion"},
        {"concept_id": "friendship", "status": "suggestion"},
        {"concept_id": "grief", "status": "invalid"},
    ]

    results = select_concept_suggestions(matches)

    assert len(results) == 1
    assert results[0]["concept_id"] == "friendship"
