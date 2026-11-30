import pytest

from data_pipeline.historical.activity import (
    resolve_boundary,
    get_career_boundaries,
    classify_release_year,
    infer_artist_activity,
    find_boundary_conflicts,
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


# --------------------------------------------------
# Boundary resolution
# --------------------------------------------------


def test_missing_boundary():
    result = resolve_boundary(
        [], {"work_period_start"}
    )

    assert result == {
        "status": "missing",
        "interval": None,
    }


def test_resolved_boundary():
    result = resolve_boundary(
        [make_boundary("work_period_start", 1950)],
        {"work_period_start"},
    )

    assert result == {
        "status": "resolved",
        "interval": (1950, 1950),
    }


def test_duplicate_consistent_boundaries():
    statements = [
        make_boundary("work_period_start", 1950),
        make_boundary("work_period_start", 1950),
    ]

    result = resolve_boundary(
        statements, {"work_period_start"}
    )

    assert result["status"] == "resolved"


def test_conflicting_boundaries():
    statements = [
        make_boundary("work_period_start", 1950),
        make_boundary("work_period_start", 1955),
    ]

    result = resolve_boundary(
        statements, {"work_period_start"}
    )

    assert result == {
        "status": "conflicting",
        "interval": None,
    }


def test_imprecise_boundary_preserved():
    result = resolve_boundary(
        [make_boundary("work_period_start", 1950, 1959)],
        {"work_period_start"},
    )

    assert result["interval"] == (1950, 1959)


def test_unrelated_properties_ignored():
    result = resolve_boundary(
        [make_boundary("death_date", 1990)],
        {"work_period_start"},
    )

    assert result["status"] == "missing"


# --------------------------------------------------
# Career and lifespan boundaries
# --------------------------------------------------


def test_complete_career_boundaries():
    boundaries = get_career_boundaries(
        make_profile()
    )

    assert boundaries["career_start"]["interval"] == (
        1950, 1950
    )

    assert boundaries["career_end"]["interval"] == (
        1980, 1980
    )

    assert boundaries["birth"]["interval"] == (
        1930, 1930
    )

    assert boundaries["death"]["interval"] == (
        1990, 1990
    )


def test_group_activity_boundaries():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("inception", 1970),
            make_boundary("dissolution", 1995),
        ],
        lifespan_boundaries=[],
    )

    boundaries = get_career_boundaries(profile)

    assert boundaries["career_start"]["interval"] == (
        1970, 1970
    )

    assert boundaries["career_end"]["interval"] == (
        1995, 1995
    )


def test_lifespan_does_not_create_career_boundaries():
    profile = make_profile(
        activity_boundaries=[]
    )

    boundaries = get_career_boundaries(profile)

    assert boundaries["career_start"]["status"] == "missing"
    assert boundaries["career_end"]["status"] == "missing"
    assert boundaries["birth"]["status"] == "resolved"
    assert boundaries["death"]["status"] == "resolved"


def test_all_boundaries_missing():
    profile = make_profile(
        activity_boundaries=[],
        lifespan_boundaries=[],
    )

    boundaries = get_career_boundaries(profile)

    assert all(
        boundary["status"] == "missing"
        for boundary in boundaries.values()
    )


# --------------------------------------------------
# Release classification
# --------------------------------------------------


@pytest.mark.parametrize(
    "year,expected",
    [
        (1920, "before_birth"),
        (1930, "before_documented_career"),
        (1949, "before_documented_career"),
        (1950, "plausible_release"),
        (1965, "plausible_release"),
        (1980, "plausible_release"),
        (1981, "after_documented_career"),
        (1990, "after_documented_career"),
        (1991, "posthumous"),
        (2026, "posthumous"),
    ],
)
def test_release_classification(year, expected):
    boundaries = get_career_boundaries(
        make_profile()
    )

    assert classify_release_year(
        year, boundaries
    ) == expected


def test_posthumous_status_takes_precedence():
    boundaries = get_career_boundaries(
        make_profile()
    )

    assert classify_release_year(
        2000, boundaries
    ) == "posthumous"


def test_conflicting_career_start():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1950),
            make_boundary("work_period_start", 1955),
        ]
    )

    boundaries = get_career_boundaries(profile)

    assert classify_release_year(
        1960, boundaries
    ) == "uncertain_boundaries"


def test_release_without_documented_boundaries():
    profile = make_profile(
        activity_boundaries=[],
        lifespan_boundaries=[],
    )

    boundaries = get_career_boundaries(profile)

    assert classify_release_year(
        1975, boundaries
    ) == "plausible_release"


@pytest.mark.parametrize(
    "year,expected",
    [
        (1949, "before_documented_career"),
        (1950, "uncertain_boundary_year"),
        (1955, "uncertain_boundary_year"),
        (1959, "uncertain_boundary_year"),
        (1960, "plausible_release"),
    ],
)
def test_imprecise_career_start(year, expected):
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1950, 1959),
        ]
    )

    boundaries = get_career_boundaries(profile)

    assert classify_release_year(
        year, boundaries
    ) == expected


@pytest.mark.parametrize(
    "year,expected",
    [
        (1979, "plausible_release"),
        (1980, "uncertain_boundary_year"),
        (1985, "uncertain_boundary_year"),
        (1989, "uncertain_boundary_year"),
        (1990, "after_documented_career"),
    ],
)
def test_imprecise_career_end(year, expected):
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_end", 1980, 1989),
        ]
    )

    boundaries = get_career_boundaries(profile)

    assert classify_release_year(
        year, boundaries
    ) == expected


# --------------------------------------------------
# Complete activity inference
# --------------------------------------------------


def test_empty_chronology():
    result = infer_artist_activity(
        make_profile()
    )

    assert result["classified_releases"] == []
    assert result["plausible_release_years"] == []
    assert result["excluded_release_years"] == []


def test_mixed_release_chronology():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1940},
            {"album_id": 2, "release_year": 1960},
            {"album_id": 3, "release_year": 1970},
            {"album_id": 4, "release_year": 1985},
            {"album_id": 5, "release_year": 2000},
        ]
    )

    result = infer_artist_activity(profile)

    assert result["plausible_release_years"] == [
        1960, 1970
    ]

    assert result["excluded_release_years"] == [
        1940, 1985, 2000
    ]

    assert len(result["classified_releases"]) == 5


def test_duplicate_release_years_deduplicated():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1960},
            {"album_id": 2, "release_year": 1960},
            {"album_id": 3, "release_year": 1955},
        ]
    )

    result = infer_artist_activity(profile)

    assert result["plausible_release_years"] == [
        1955, 1960
    ]

    assert len(result["classified_releases"]) == 3


def test_original_album_evidence_preserved():
    album = {
        "album_id": 1,
        "release_year": 1965,
        "title": "Example album",
        "date_source": "release_date_raw",
        "release_date_raw": "1965",
    }

    profile = make_profile(
        album_chronology=[album]
    )

    result = infer_artist_activity(profile)

    classified = result["classified_releases"][0]

    for key, value in album.items():
        assert classified[key] == value


def test_original_profile_not_modified():
    album = {
        "album_id": 1,
        "release_year": 1965,
    }

    profile = make_profile(
        album_chronology=[album]
    )

    infer_artist_activity(profile)

    assert "activity_status" not in album


def test_no_artificial_continuous_activity():
    profile = make_profile(
        album_chronology=[
            {"album_id": 1, "release_year": 1950},
            {"album_id": 2, "release_year": 1980},
        ]
    )

    result = infer_artist_activity(profile)

    assert result["plausible_release_years"] == [
        1950, 1980
    ]


def test_artist_identity_preserved():
    result = infer_artist_activity(
        make_profile(artist_id=42)
    )

    assert result["artist_id"] == 42

@pytest.mark.parametrize(
    "start,end,birth,death,expected",
    [
        (1980, 1950, 1930, 1990, "reversed_career"),
        (1950, 1980, 1990, 1930, "reversed_lifespan"),
        (1920, 1980, 1930, 1990, "career_before_birth"),
        (1920, 1925, 1930, 1990, "career_end_before_birth"),
        (2000, 2010, 1930, 1990, "career_start_after_death"),
        (1950, 2000, 1930, 1990, "career_end_after_death"),
    ],
)
def test_cross_boundary_conflicts(
    start, end, birth, death, expected
):
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", start),
            make_boundary("work_period_end", end),
        ],
        lifespan_boundaries=[
            make_boundary("birth_date", birth),
            make_boundary("death_date", death),
        ],
    )

    boundaries = get_career_boundaries(profile)

    assert expected in find_boundary_conflicts(boundaries)


def test_consistent_boundaries():
    boundaries = get_career_boundaries(make_profile())

    assert find_boundary_conflicts(boundaries) == []


def test_missing_boundaries_not_contradictory():
    profile = make_profile(
        activity_boundaries=[],
        lifespan_boundaries=[],
    )

    boundaries = get_career_boundaries(profile)

    assert find_boundary_conflicts(boundaries) == []


def test_inconsistent_career_excludes_releases():
    profile = make_profile(
        activity_boundaries=[
            make_boundary("work_period_start", 1980),
            make_boundary("work_period_end", 1950),
        ],
        album_chronology=[
            {"album_id": 1, "release_year": 1965},
        ],
    )

    result = infer_artist_activity(profile)

    assert "reversed_career" in result["boundary_conflicts"]

    assert result["plausible_release_years"] == []

    assert (
        result["classified_releases"][0]["activity_status"]
        == "inconsistent_boundaries"
    )