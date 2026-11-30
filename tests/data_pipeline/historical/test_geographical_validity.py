import pytest

from data_pipeline.historical.geography import (
    extract_qualifier_intervals,
    evaluate_geographical_validity,
)


def make_time(
    year=1900,
    precision=9,
    calendar="http://www.wikidata.org/entity/Q1985727",
    snaktype="value",
    datatype="time",
    before=0,
    after=0,
):
    return {
        "snaktype": snaktype,
        "datatype": datatype,
        "datavalue": {
            "type": "time",
            "value": {
                "time": f"+{year:04d}-00-00T00:00:00Z",
                "precision": precision,
                "calendarmodel": calendar,
                "before": before,
                "after": after,
                "timezone": 0,
            },
        },
    }


def make_period(start=1900, end=1950):
    return {
        "P580": [make_time(start)],
        "P582": [make_time(end)],
    }


@pytest.mark.parametrize(
    "year,expected",
    [
        (1899, "invalid"),
        (1900, "uncertain"),
        (1901, "valid"),
        (1925, "valid"),
        (1949, "valid"),
        (1950, "uncertain"),
        (1951, "invalid"),
    ],
)
def test_bounded_membership(year, expected):

    assert evaluate_geographical_validity(
        make_period(),
        year,
    ) == expected


def test_undated_relationship():

    assert evaluate_geographical_validity(
        {},
        1925,
    ) == "undated"


def test_nontemporal_qualifiers():

    assert evaluate_geographical_validity(
        {"P518": []},
        1925,
    ) == "undated"


@pytest.mark.parametrize(
    "year,expected",
    [
        (1899, "invalid"),
        (1900, "uncertain"),
        (1925, "uncertain"),
    ],
)
def test_start_only(year, expected):

    assert evaluate_geographical_validity(
        {"P580": [make_time(1900)]},
        year,
    ) == expected


@pytest.mark.parametrize(
    "year,expected",
    [
        (1925, "uncertain"),
        (1950, "uncertain"),
        (1951, "invalid"),
    ],
)
def test_end_only(year, expected):

    assert evaluate_geographical_validity(
        {"P582": [make_time(1950)]},
        year,
    ) == expected


@pytest.mark.parametrize(
    "year,expected",
    [
        (1924, "uncertain"),
        (1925, "valid"),
        (1926, "uncertain"),
    ],
)
def test_point_in_time(year, expected):

    assert evaluate_geographical_validity(
        {"P585": [make_time(1925)]},
        year,
    ) == expected


def test_multiple_points_in_time():

    qualifiers = {
        "P585": [
            make_time(1925),
            make_time(1935),
        ],
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "valid"

    assert evaluate_geographical_validity(
        qualifiers, 1935
    ) == "valid"

    assert evaluate_geographical_validity(
        qualifiers, 1930
    ) == "uncertain"


def test_conflicting_boundaries():

    assert evaluate_geographical_validity(
        make_period(1950, 1900),
        1925,
    ) == "uncertain"


def test_multiple_start_boundaries():

    qualifiers = {
        "P580": [
            make_time(1900),
            make_time(1910),
        ],
        "P582": [make_time(1950)],
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "uncertain"


def test_multiple_end_boundaries():

    qualifiers = {
        "P580": [make_time(1900)],
        "P582": [
            make_time(1950),
            make_time(1960),
        ],
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "uncertain"


def test_mixed_temporal_qualifiers():

    qualifiers = {
        **make_period(),
        "P585": [make_time(1925)],
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "uncertain"


@pytest.mark.parametrize(
    "year,expected",
    [
        (1899, "invalid"),
        (1905, "uncertain"),
        (1910, "valid"),
        (1955, "uncertain"),
        (1960, "invalid"),
    ],
)
def test_decade_precision_boundaries(year, expected):

    qualifiers = {
        "P580": [make_time(1900, precision=8)],
        "P582": [make_time(1950, precision=8)],
    }

    assert evaluate_geographical_validity(
        qualifiers, year
    ) == expected


def test_uncertain_start_boundary():

    qualifiers = {
        "P580": [
            make_time(
                1900,
                before=2,
                after=2,
            )
        ],
        "P582": [make_time(1950)],
    }

    assert evaluate_geographical_validity(
        qualifiers, 1897
    ) == "invalid"

    assert evaluate_geographical_validity(
        qualifiers, 1901
    ) == "uncertain"

    assert evaluate_geographical_validity(
        qualifiers, 1903
    ) == "valid"


def test_unsupported_calendar():

    qualifiers = {
        "P580": [
            make_time(
                calendar=(
                    "http://www.wikidata.org/entity/Q1985786"
                )
            )
        ],
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "uncertain"


@pytest.mark.parametrize("precision", [6, 12, 13, 14])
def test_unsupported_precision(precision):

    qualifiers = {
        "P580": [make_time(precision=precision)]
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "uncertain"


@pytest.mark.parametrize("snaktype", ["novalue", "somevalue"])
def test_unknown_temporal_value(snaktype):

    qualifiers = {
        "P580": [make_time(snaktype=snaktype)]
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "uncertain"


def test_wrong_datatype():

    qualifiers = {
        "P580": [make_time(datatype="string")]
    }

    assert evaluate_geographical_validity(
        qualifiers, 1925
    ) == "uncertain"


def test_missing_datavalue():

    claim = make_time()
    del claim["datavalue"]

    assert evaluate_geographical_validity(
        {"P580": [claim]},
        1925,
    ) == "uncertain"


def test_malformed_time():

    claim = make_time()

    claim["datavalue"]["value"]["time"] = "invalid"

    assert evaluate_geographical_validity(
        {"P580": [claim]},
        1925,
    ) == "uncertain"


@pytest.mark.parametrize(
    "property_id",
    ["P580", "P582", "P585"],
)
def test_empty_temporal_qualifier(property_id):

    assert evaluate_geographical_validity(
        {property_id: []},
        1925,
    ) == "uncertain"


@pytest.mark.parametrize(
    "year",
    [0, -1900, None, "1925", 1925.5, True],
)
def test_invalid_requested_year(year):

    with pytest.raises(ValueError):
        evaluate_geographical_validity({}, year)


@pytest.mark.parametrize(
    "qualifiers",
    [None, [], "invalid"],
)
def test_invalid_qualifier_structure(qualifiers):

    with pytest.raises(ValueError):
        evaluate_geographical_validity(
            qualifiers,
            1925,
        )


def test_extract_qualifier_interval():

    intervals = extract_qualifier_intervals(
        {"P580": [make_time(1900)]},
        "P580",
    )

    assert len(intervals) == 1
    assert intervals[0].start_year == 1900
    assert intervals[0].end_year == 1900
    assert intervals[0].precision == 9


def test_missing_qualifier_property():

    assert extract_qualifier_intervals(
        {},
        "P580",
    ) == []