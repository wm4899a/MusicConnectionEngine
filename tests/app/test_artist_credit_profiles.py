"""Tests for bounded artist contribution retrieval."""

from unittest.mock import Mock

import pytest

from app.artist_credits import (
    CREDIT_PAGE_SIZE,
    get_artist_credits,
)


def test_credit_summary_and_page():
    roles = [
        {"role": "engineer", "credit_count": 12},
        {"role": "producer", "credit_count": 3},
    ]

    rows = [{"credit_id": 10, "role": "engineer"}]

    query = Mock(side_effect=[roles, rows])

    result = get_artist_credits(42, 2, query)

    assert result["total"] == 15
    assert result["roles"] == roles
    assert result["rows"] == rows
    assert result["page"] == 2
    assert result["size"] == CREDIT_PAGE_SIZE

    assert query.call_args_list[0].args[1] == (42,)

    assert query.call_args_list[1].args[1] == (
        42, CREDIT_PAGE_SIZE, CREDIT_PAGE_SIZE
    )


def test_artist_without_credits():
    query = Mock(return_value=[])

    result = get_artist_credits(42, 1, query)

    assert result["total"] == 0
    assert result["rows"] == []
    assert query.call_count == 1


def test_page_beyond_available_credits():
    query = Mock(return_value=[
        {"role": "instrument", "credit_count": 2}
    ])

    result = get_artist_credits(42, 2, query)

    assert result["total"] == 2
    assert result["rows"] == []
    assert query.call_count == 1


@pytest.mark.parametrize("page", [0, -1])
def test_invalid_page(page):
    query = Mock()

    with pytest.raises(ValueError):
        get_artist_credits(42, page, query)

    query.assert_not_called()
