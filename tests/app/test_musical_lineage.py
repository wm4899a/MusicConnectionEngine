import pytest

from app.musical_lineage import get_album_lineage


def test_missing_lineage_table():
    def fetch_rows(query, params=()):
        return [{"present": None}]

    assert get_album_lineage(1, fetch_rows) == []


@pytest.mark.parametrize("limit", [0, -1, 101])
def test_invalid_limit(limit):
    def fetch_rows(*args):
        pytest.fail("Invalid limits should not query the database")

    with pytest.raises(ValueError):
        get_album_lineage(
            1, fetch_rows, limit_per_type=limit
        )


def test_retrieval_contract():
    calls = []

    expected = [
        {
            "entity_type": "recording",
            "relationship_type": "samples material",
            "entity0_on_album": False,
            "entity1_on_album": True,
        },
        {
            "entity_type": "work",
            "relationship_type": "arrangement",
            "entity0_on_album": True,
            "entity1_on_album": False,
        },
    ]

    def fetch_rows(query, params=()):
        calls.append((query, params))

        if len(calls) == 1:
            return [{"present": True}]

        return expected

    result = get_album_lineage(
        123, fetch_rows, limit_per_type=10
    )

    assert result == expected
    assert len(calls) == 2
    assert calls[1][1] == (123, 10)


def test_album_without_lineage():
    def fetch_rows(query, params=()):
        if "to_regclass" in query:
            return [{"present": True}]

        return []

    assert get_album_lineage(1, fetch_rows) == []
