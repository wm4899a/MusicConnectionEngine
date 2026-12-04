import pytest

from data_pipeline.runners.plan_album_lyrics import build_plan


def test_feasible_album_selected():

    result = build_plan(
        {10: [1, 2, 3, 4, 5, 6]},
        {1},
        {2, 3, 4},
    )

    assert len(result["selected_albums"]) == 1

    album = result["selected_albums"][0]

    assert album["required"] == 3
    assert album["deficit"] == 2
    assert result["recording_ids"] == [2, 3, 4]


def test_odd_track_count_rounds_up():

    result = build_plan(
        {10: range(1, 8)},
        {1},
        {2, 3, 4, 5},
    )

    album = result["selected_albums"][0]

    assert album["required"] == 4
    assert album["deficit"] == 3


def test_infeasible_album_excluded():

    result = build_plan(
        {10: range(1, 11)},
        {1},
        {2, 3},
    )

    assert result["selected_albums"] == []
    assert result["recording_ids"] == []


def test_short_release_excluded():

    result = build_plan(
        {10: [1, 2]},
        set(),
        {1, 2},
    )

    assert result["selected_albums"] == []


def test_already_eligible_album_excluded():

    result = build_plan(
        {10: [1, 2, 3, 4]},
        {1, 2, 3},
        {4},
    )

    assert result["selected_albums"] == []


def test_shared_recordings_deduplicated():

    result = build_plan(
        {
            10: [1, 2, 3, 4],
            20: [1, 2, 3, 5],
        },
        {1},
        {2, 3, 4, 5},
    )

    assert len(result["selected_albums"]) == 2
    assert result["recording_ids"] == [2, 3, 4, 5]

    assert result["available_candidate_associations"] == 6


def test_budget_enforced():

    result = build_plan(
        {
            10: [1, 2, 3, 4],
            20: [5, 6, 7, 8],
        },
        {1, 5},
        {2, 3, 4, 6, 7, 8},
        budget=4,
    )

    assert len(result["selected_albums"]) == 1
    assert len(result["recording_ids"]) <= 4


def test_target_enforced():

    result = build_plan(
        {
            10: [1, 2, 3],
            20: [4, 5, 6],
        },
        set(),
        {1, 2, 3, 4, 5, 6},
        target=1,
    )

    assert len(result["selected_albums"]) == 1


def test_smaller_deficit_prioritized():

    result = build_plan(
        {
            10: [1, 2, 3, 4],
            20: [5, 6, 7, 8],
        },
        {5, 6},
        {1, 2, 3, 4, 7, 8},
        target=1,
    )

    assert result["selected_albums"][0]["album_id"] == 20


def test_supported_recordings_not_requested():

    result = build_plan(
        {10: [1, 2, 3, 4]},
        {1},
        {1, 2, 3, 4},
    )

    assert 1 not in result["recording_ids"]


def test_duplicate_album_recordings():

    result = build_plan(
        {10: [1, 1, 2, 3, 4]},
        {1},
        {2, 3, 4},
    )

    assert result["selected_albums"][0]["total_recordings"] == 4


def test_deterministic_selection():

    recordings = {
        10: [1, 2, 3],
        20: [4, 5, 6],
    }

    first = build_plan(
        recordings,
        set(),
        set(range(1, 7)),
    )

    second = build_plan(
        dict(reversed(list(recordings.items()))),
        set(),
        set(range(1, 7)),
    )

    assert first == second


@pytest.mark.parametrize("target,budget", [
    (0, 100),
    (100, 0),
    (-1, 100),
    (100, -1),
])
def test_invalid_configuration(target, budget):

    with pytest.raises(ValueError):
        build_plan(
            {},
            set(),
            set(),
            target=target,
            budget=budget,
        )
