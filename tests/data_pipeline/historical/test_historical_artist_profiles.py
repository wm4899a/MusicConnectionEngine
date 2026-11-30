import pytest

from data_pipeline.historical.artist_profiles import (
    classify_location_evidence,
    classify_temporal_evidence,
    extract_supported_interval,
    build_location_evidence,
    build_temporal_evidence,
    build_artist_profile,
)


def make_time(year=1960, precision=9, **overrides):
    value = {
        "time": f"+{year:04d}-01-01T00:00:00Z",
        "precision": precision,
        "before": 0,
        "after": 0,
        "timezone": 0,
        "calendarmodel": (
            "http://www.wikidata.org/entity/Q1985727"
        ),
    }

    value.update(overrides)

    return value


def make_location(**overrides):
    statement = {
        "artist_id": 1,
        "entity_id": 100,
        "property_name": "work_location",
        "statement_rank": "normal",
        "wikidata_statement_id": "Q123$location",
        "qualifiers": {},
        "source_name": "Wikidata",
        "source_url": "https://www.wikidata.org/wiki/Q123",
        "source_references": [],
    }

    statement.update(overrides)

    return statement


def make_temporal(**overrides):
    statement = {
        "artist_id": 1,
        "property_name": "work_period_start",
        "statement_rank": "normal",
        "wikidata_statement_id": "Q123$temporal",
        "raw_time": make_time(),
        "qualifiers": {},
        "source_name": "Wikidata",
        "source_url": "https://www.wikidata.org/wiki/Q123",
        "source_references": [],
    }

    statement.update(overrides)

    return statement


# --------------------------------------------------
# Evidence classification
# --------------------------------------------------


@pytest.mark.parametrize(
    "property_name,expected",
    [
        ("work_location", "professional_activity"),
        ("residence", "documented_presence"),
        ("formation_location", "group_formation"),
        ("birthplace", "biographical_origin"),
        ("country_of_origin", "geographical_origin"),
        ("citizenship", "national_affiliation"),
        ("deathplace", "biographical_endpoint"),
        ("location", "unspecified_location"),
        ("genre", None),
        ("unknown", None),
    ],
)
def test_location_classification(property_name, expected):
    assert classify_location_evidence(
        property_name
    ) == expected


@pytest.mark.parametrize(
    "property_name,expected",
    [
        ("work_period_start", "activity_boundary"),
        ("work_period_end", "activity_boundary"),
        ("inception", "activity_boundary"),
        ("dissolution", "activity_boundary"),
        ("birth_date", "lifespan_boundary"),
        ("death_date", "lifespan_boundary"),
        ("point_in_time", None),
        ("unknown", None),
    ],
)
def test_temporal_classification(property_name, expected):
    assert classify_temporal_evidence(
        property_name
    ) == expected


# --------------------------------------------------
# Temporal interpretation
# --------------------------------------------------


def test_supported_year_interval():
    interval = extract_supported_interval(
        make_time(1960)
    )

    assert interval.start_year == 1960
    assert interval.end_year == 1960
    assert interval.precision == 9


def test_decade_interval():
    interval = extract_supported_interval(
        make_time(1960, precision=8)
    )

    assert interval.start_year == 1960
    assert interval.end_year == 1969


@pytest.mark.parametrize(
    "raw_time",
    [
        None,
        [],
        "1960",
        {},
        make_time(calendarmodel="unsupported"),
        make_time(time="invalid"),
        make_time(precision=6),
        make_time(time="-0044-01-01T00:00:00Z"),
    ],
)
def test_unsupported_temporal_values(raw_time):
    assert extract_supported_interval(raw_time) is None


# --------------------------------------------------
# Location evidence
# --------------------------------------------------


def test_location_evidence():
    result = build_location_evidence(
        make_location()
    )

    assert result["entity_id"] == 100
    assert result["evidence_type"] == "professional_activity"
    assert result["property_name"] == "work_location"
    assert result["statement_rank"] == "normal"


@pytest.mark.parametrize("rank", ["normal", "preferred"])
def test_supported_location_ranks(rank):
    result = build_location_evidence(
        make_location(statement_rank=rank)
    )

    assert result is not None


@pytest.mark.parametrize(
    "rank",
    ["deprecated", "unknown", None],
)
def test_unsupported_location_ranks(rank):
    assert build_location_evidence(
        make_location(statement_rank=rank)
    ) is None


def test_unknown_location_property():
    assert build_location_evidence(
        make_location(property_name="genre")
    ) is None


def test_location_provenance_preserved():
    statement = make_location(
        qualifiers={"P580": [{"example": "qualifier"}]},
        source_references=[{"example": "reference"}],
    )

    result = build_location_evidence(statement)

    for field in (
        "qualifiers",
        "source_references",
        "source_name",
        "source_url",
        "wikidata_statement_id",
    ):
        assert result[field] == statement[field]


# --------------------------------------------------
# Temporal evidence
# --------------------------------------------------


def test_activity_temporal_evidence():
    result = build_temporal_evidence(
        make_temporal()
    )

    assert result["evidence_type"] == "activity_boundary"
    assert result["start_year"] == 1960
    assert result["end_year"] == 1960
    assert result["precision"] == 9


def test_lifespan_temporal_evidence():
    result = build_temporal_evidence(
        make_temporal(
            property_name="birth_date",
            raw_time=make_time(1940),
        )
    )

    assert result["evidence_type"] == "lifespan_boundary"
    assert result["start_year"] == 1940


@pytest.mark.parametrize("rank", ["normal", "preferred"])
def test_supported_temporal_ranks(rank):
    assert build_temporal_evidence(
        make_temporal(statement_rank=rank)
    ) is not None


@pytest.mark.parametrize(
    "rank",
    ["deprecated", "unknown", None],
)
def test_unsupported_temporal_ranks(rank):
    assert build_temporal_evidence(
        make_temporal(statement_rank=rank)
    ) is None


def test_unknown_temporal_property():
    assert build_temporal_evidence(
        make_temporal(property_name="unknown")
    ) is None


def test_invalid_temporal_evidence():
    assert build_temporal_evidence(
        make_temporal(raw_time=None)
    ) is None


def test_temporal_provenance_preserved():
    statement = make_temporal(
        qualifiers={"P1480": [{"example": "qualifier"}]},
        source_references=[{"example": "reference"}],
    )

    result = build_temporal_evidence(statement)

    for field in (
        "qualifiers",
        "source_references",
        "source_name",
        "source_url",
        "wikidata_statement_id",
    ):
        assert result[field] == statement[field]


# --------------------------------------------------
# Artist historical profiles
# --------------------------------------------------


def test_empty_artist_profile():
    assert build_artist_profile(1, [], []) == {
        "artist_id": 1,
        "locations": [],
        "activity_boundaries": [],
        "lifespan_boundaries": [],
    }


def test_complete_artist_profile():
    locations = [
        make_location(property_name="work_location"),
        make_location(property_name="birthplace"),
    ]

    temporal = [
        make_temporal(property_name="work_period_start"),
        make_temporal(property_name="work_period_end"),
        make_temporal(property_name="birth_date"),
        make_temporal(property_name="death_date"),
    ]

    profile = build_artist_profile(
        1,
        locations,
        temporal,
    )

    assert profile["artist_id"] == 1
    assert len(profile["locations"]) == 2
    assert len(profile["activity_boundaries"]) == 2
    assert len(profile["lifespan_boundaries"]) == 2


def test_invalid_statements_excluded():
    profile = build_artist_profile(
        1,
        [
            make_location(statement_rank="deprecated"),
            make_location(property_name="genre"),
        ],
        [
            make_temporal(raw_time=None),
            make_temporal(statement_rank="deprecated"),
        ],
    )

    assert profile["locations"] == []
    assert profile["activity_boundaries"] == []
    assert profile["lifespan_boundaries"] == []


def test_conflicting_dates_preserved():
    profile = build_artist_profile(
        1,
        [],
        [
            make_temporal(
                raw_time=make_time(1950),
                wikidata_statement_id="Q123$first",
            ),
            make_temporal(
                raw_time=make_time(1955),
                wikidata_statement_id="Q123$second",
            ),
        ],
    )

    years = [
        item["start_year"]
        for item in profile["activity_boundaries"]
    ]

    assert years == [1950, 1955]


def test_lifespan_not_treated_as_activity():
    profile = build_artist_profile(
        1,
        [],
        [
            make_temporal(
                property_name="birth_date",
                raw_time=make_time(1920),
            ),
            make_temporal(
                property_name="death_date",
                raw_time=make_time(1990),
            ),
        ],
    )

    assert profile["activity_boundaries"] == []
    assert len(profile["lifespan_boundaries"]) == 2


def test_foreign_artist_location_rejected():
    with pytest.raises(ValueError, match="another artist"):
        build_artist_profile(
            1,
            [make_location(artist_id=2)],
            [],
        )


def test_foreign_artist_temporal_fact_rejected():
    with pytest.raises(ValueError, match="another artist"):
        build_artist_profile(
            1,
            [],
            [make_temporal(artist_id=2)],
        )