import pytest

from data_pipeline.runners.import_historical_expansion import (
    qualifying_release,
    select_full,
    select_pilot,
    period,
    build_group,
)


@pytest.mark.parametrize("kind, secondary, expected", [
    ("Album", [], True),
    ("Single", [], True),
    ("EP", [], True),
    ("Album", ["Compilation"], True),
    ("Album", ["Live"], True),
    ("Album", ["Audiobook"], False),
    ("Single", ["Spokenword"], False),
    ("Album", ["Audio drama"], False),
    ("Broadcast", [], False),
    (None, [], False),
])
def test_qualification(kind, secondary, expected):
    assert qualifying_release({
        "primary_type": kind,
        "secondary_types": secondary,
    }) == expected


def make_release(mid, year, kind="Single"):
    return {
        "musicbrainz_id": mid,
        "title": "Historical record",
        "primary_type": kind,
        "secondary_types": [],
        "official_release_date_raw": year,
        "artist_credits": [{
            "musicbrainz_id": "artist-1",
            "name": "Historical artist",
            "credited_as": "Historical artist",
        }],
    }


def test_full_selection():
    first = make_release("release-1", "1905")
    second = make_release("release-2", "1930", "Album")
    excluded = make_release("release-3", "1940", "Other")

    assert select_full([
        first, second, excluded
    ]) == [first, second]


def test_pilot_period_balance():
    artists = {
        "artist-1": {"country": "CU"}
    }

    releases = [
        make_release(f"{year}-{index}", str(year))
        for year in range(1900, 1960, 10)
        for index in range(12)
    ]

    selected = select_pilot(
        releases, artists, per_period=10
    )

    assert len(selected) == 60

    for year in range(1900, 1960, 10):
        assert sum(
            period(r) == year for r in selected
        ) == 10


def test_source_date_precision_preserved():
    release = make_release("release-1", "1924-06")

    group = build_group(
        release, {"artist-1": 42}
    )

    assert group["first-release-date"] == "1924-06"
    assert group["primary-type"] == "Single"
    assert group["credits"][0]["artist_id"] == 42
    assert group["_historical_source_evidence"] == release
    assert group["_date_basis"] == (
        "earliest_documented_official_edition"
    )
