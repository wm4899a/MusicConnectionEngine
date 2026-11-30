import pytest

from data_pipeline.historical.temporal import (
    YearInterval,
    extract_year,
    interpret_year_interval,
    intervals_overlap,
    get_interval_overlap,
)


def make_time(
    year=1950,
    precision=9,
    before=0,
    after=0,
):
    return {
        "time": f"{year:+05d}-00-00T00:00:00Z",
        "precision": precision,
        "before": before,
        "after": after,
    }


# Year extraction


@pytest.mark.parametrize(
    "value,expected",
    [
        ("+1950-00-00T00:00:00Z", 1950),
        ("+0001-00-00T00:00:00Z", 1),
        ("-0500-00-00T00:00:00Z", -500),
        ("+00000001950-00-00T00:00:00Z", 1950),
    ],
)
def test_extract_year(value, expected):
    assert extract_year(value) == expected


@pytest.mark.parametrize(
    "value",
    [None, "", "1950", "invalid", 1950],
)
def test_invalid_time_format(value):
    with pytest.raises(ValueError):
        extract_year(value)


# Temporal precision


@pytest.mark.parametrize("precision", [9, 10, 11])
def test_year_level_precision(precision):
    result = interpret_year_interval(
        make_time(1950, precision)
    )

    assert result == YearInterval(
        1950, 1950, precision
    )


def test_decade_precision():
    assert interpret_year_interval(
        make_time(1975, 8)
    ) == YearInterval(1970, 1979, 8)


def test_century_precision():
    assert interpret_year_interval(
        make_time(1850, 7)
    ) == YearInterval(1801, 1900, 7)


def test_century_boundary():
    assert interpret_year_interval(
        make_time(1900, 7)
    ) == YearInterval(1801, 1900, 7)


@pytest.mark.parametrize(
    "precision",
    [0, 5, 6, 12, 13, 14],
)
def test_unsupported_precision(precision):
    assert interpret_year_interval(
        make_time(1950, precision)
    ) is None


@pytest.mark.parametrize(
    "precision",
    [None, "9", True],
)
def test_invalid_precision(precision):
    with pytest.raises(ValueError):
        interpret_year_interval(
            make_time(1950, precision)
        )


@pytest.mark.parametrize("year", [-500, 0])
def test_unsupported_historical_years(year):
    assert interpret_year_interval(
        make_time(year)
    ) is None


# Temporal uncertainty


def test_year_uncertainty():
    assert interpret_year_interval(
        make_time(1950, 9, before=2, after=3)
    ) == YearInterval(1948, 1953, 9)


def test_decade_uncertainty():
    assert interpret_year_interval(
        make_time(1950, 8, before=1, after=1)
    ) == YearInterval(1940, 1969, 8)


def test_century_uncertainty():
    assert interpret_year_interval(
        make_time(1850, 7, before=1, after=1)
    ) == YearInterval(1701, 2000, 7)


@pytest.mark.parametrize(
    "before,after",
    [
        (-1, 0),
        (0, -1),
        ("1", 0),
        (0, None),
        (True, 0),
    ],
)
def test_invalid_uncertainty(before, after):
    with pytest.raises(ValueError):
        interpret_year_interval(
            make_time(
                before=before,
                after=after,
            )
        )


@pytest.mark.parametrize("precision", [10, 11])
def test_unsupported_fine_precision_uncertainty(
    precision,
):
    assert interpret_year_interval(
        make_time(
            precision=precision,
            before=1,
        )
    ) is None


# Interval comparisons


def test_invalid_interval():
    with pytest.raises(ValueError):
        YearInterval(2000, 1900, 9)


def test_overlapping_intervals():
    first = YearInterval(1950, 1980, 9)
    second = YearInterval(1970, 1990, 9)

    assert intervals_overlap(first, second)

    assert get_interval_overlap(
        first, second
    ) == YearInterval(1970, 1980, 9)


def test_non_overlapping_intervals():
    first = YearInterval(1900, 1920, 9)
    second = YearInterval(1950, 1970, 9)

    assert not intervals_overlap(first, second)

    assert get_interval_overlap(
        first, second
    ) is None


def test_inclusive_boundary_overlap():
    first = YearInterval(1950, 1960, 9)
    second = YearInterval(1960, 1970, 9)

    assert get_interval_overlap(
        first, second
    ) == YearInterval(1960, 1960, 9)


def test_contained_interval():
    first = YearInterval(1900, 2000, 9)
    second = YearInterval(1970, 1979, 8)

    assert get_interval_overlap(
        first, second
    ) == second


def test_identical_intervals():
    interval = YearInterval(1950, 1960, 9)

    assert get_interval_overlap(
        interval, interval
    ) == interval


def test_overlap_symmetry():
    first = YearInterval(1950, 1980, 9)
    second = YearInterval(1970, 1979, 8)

    assert get_interval_overlap(
        first, second
    ) == get_interval_overlap(
        second, first
    )