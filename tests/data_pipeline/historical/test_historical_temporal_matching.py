import pytest

from data_pipeline.historical.activity import (
    infer_artist_activity,
    get_documented_career_interval,
)

from data_pipeline.historical.temporal_matching import (
    get_context_temporal_evidence,
)


def make_boundary(property_name, start, end=None):
    return {
        "property_name": property_name,
        "start_year": start,
        "end_year": start if end is None else end,
    }


def make_profile(**overrides):
    profile = {
        "artist_id": 1,
        "activity_boundaries": [
            make_boundary("work_period_start", 1950),
            make_boundary("work_period_end", 1980),
        ],
        "lifespan_boundaries": [
            make_boundary("birth_date", 1930),
            make_boundary("death_date", 1990),
        ],
        "album_chronology": [],
    }

    profile.update(overrides)

    return profile


def make_scope(start=1960, end=1970):
    return {
        "start_year": start,
        "end_year": end,
    }


# --------------------------------------------------
# Documented career intervals
# --------------------------------------------------


def test_complete_career_interval():
    activity = infer_artist_activity(make_profile())

    assert get_documented_career_interval(
        activity
    ) == (1950, 1980)


@pytest.mark.parametrize(
    "properties",
    [
        ["work_period_start"],
        ["work_period_end"],
        [],
    ],
)
def test_missing_career_boundaries(properties):
    profile = make_profile()

    profile["activity_boundaries"] = [
        statement
        for statement in profile["activity_boundaries"]
        if statement["property_name"] in properties
    ]

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(activity) is None


def test_conflicting_career_boundaries():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1950),
            make_boundary("work_period_start", 1955),
            make_boundary("work_period_end", 1980),
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(activity) is None


def test_conflicting_lifespan_boundaries():
    profile = make_profile(
        lifespan_boundaries=[
            make_boundary("birth_date", 1930),
            make_boundary("birth_date", 1935),
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(activity) is None


def test_reversed_career_boundaries():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1980),
            make_boundary("work_period_end", 1950),
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(activity) is None


def test_imprecise_career_boundaries():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1950, 1959),
            make_boundary("work_period_end", 1980, 1989),
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(
        activity
    ) == (1959, 1980)


def test_overlapping_uncertain_boundaries():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1950, 1960),
            make_boundary("work_period_end", 1955, 1965),
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(activity) is None


def test_missing_lifespan_boundaries():
    profile = make_profile(lifespan_boundaries=[])

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(
        activity
    ) == (1950, 1980)


def test_imprecise_lifespan_limits_career():
    profile = make_profile(
        lifespan_boundaries=[
            make_boundary("birth_date", 1945, 1955),
            make_boundary("death_date", 1975, 1985),
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(
        activity
    ) == (1955, 1975)


def test_group_career_interval():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("inception", 1960),
            make_boundary("dissolution", 1975),
        ],
        lifespan_boundaries=[],
    )

    activity = infer_artist_activity(profile)

    assert get_documented_career_interval(
        activity
    ) == (1960, 1975)


# --------------------------------------------------
# Historical temporal evidence
# --------------------------------------------------


def test_career_only_evidence():
    activity = infer_artist_activity(make_profile())

    result = get_context_temporal_evidence(
        activity, make_scope()
    )

    assert (
        result["evidence_type"]
        == "documented_career_interval"
    )

    assert result["overlapping_release_years"] == []
    assert result["career_overlap"]["overlap_years"] == 11


def test_release_only_evidence():
    profile = make_profile(
        activity_boundaries=[],
        album_chronology=[
            {"album_id": 1, "release_year": 1965},
        ],
    )

    activity = infer_artist_activity(profile)

    result = get_context_temporal_evidence(
        activity, make_scope()
    )

    assert result["evidence_type"] == "observed_release"
    assert result["overlapping_release_years"] == [1965]
    assert result["career_overlap"] is None


def test_combined_release_and_career_evidence():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1965},
        ]
    )

    activity = infer_artist_activity(profile)

    result = get_context_temporal_evidence(
        activity, make_scope()
    )

    assert result["evidence_type"] == "release_and_career"
    assert result["overlapping_release_years"] == [1965]
    assert result["career_overlap"]["overlap_years"] == 11


def test_no_temporal_overlap():
    activity = infer_artist_activity(make_profile())

    assert get_context_temporal_evidence(
        activity, make_scope(2000, 2010)
    ) is None


def test_lifespan_alone_insufficient():
    profile = make_profile(activity_boundaries=[])

    activity = infer_artist_activity(profile)

    assert get_context_temporal_evidence(
        activity, make_scope()
    ) is None


@pytest.mark.parametrize(
    "start,end",
    [
        (None, 1970),
        (1960, None),
        (None, None),
    ],
)
def test_incomplete_historical_scope(start, end):
    activity = infer_artist_activity(make_profile())

    assert get_context_temporal_evidence(
        activity, make_scope(start, end)
    ) is None


def test_posthumous_release_excluded():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 2000},
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_context_temporal_evidence(
        activity, make_scope(2000, 2000)
    ) is None


def test_inconsistent_boundaries_excluded():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1980),
            make_boundary("work_period_end", 1950),
        ]
    )

    activity = infer_artist_activity(profile)

    assert get_context_temporal_evidence(
        activity, make_scope()
    ) is None


def test_release_years_deduplicated():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1965},
            {"album_id": 2, "release_year": 1965},
            {"album_id": 3, "release_year": 1962},
        ]
    )

    activity = infer_artist_activity(profile)

    result = get_context_temporal_evidence(
        activity, make_scope()
    )

    assert result["overlapping_release_years"] == [
        1962, 1965
    ]


def test_single_year_historical_event():
    activity = infer_artist_activity(make_profile())

    result = get_context_temporal_evidence(
        activity, make_scope(1965, 1965)
    )

    assert result["career_overlap"]["overlap_years"] == 1


def test_inclusive_career_boundary():
    activity = infer_artist_activity(make_profile())

    result = get_context_temporal_evidence(
        activity, make_scope(1980, 1990)
    )

    assert result["career_overlap"]["overlap_start"] == 1980
    assert result["career_overlap"]["overlap_end"] == 1980
    assert result["career_overlap"]["overlap_years"] == 1