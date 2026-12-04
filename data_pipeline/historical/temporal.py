import re
from dataclasses import dataclass


@dataclass(frozen=True)
class YearInterval:
    """Inclusive historical year interval."""

    start_year: int
    end_year: int
    precision: int

    def __post_init__(self):
        if self.start_year > self.end_year:
            raise ValueError(
                "Interval start cannot follow interval end."
            )


def extract_year(time_value):
    """Extract a signed year from a Wikidata time value."""

    if not isinstance(time_value, str):
        raise ValueError("Invalid historical time value.")

    match = re.fullmatch(
        r"([+-])(\d+)-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",
        time_value,
    )

    if not match:
        raise ValueError("Invalid historical time format.")

    sign, digits = match.groups()

    year = int(digits)

    return -year if sign == "-" else year


def interpret_year_interval(raw_time):
    """Interpret supported temporal precision as a year interval."""

    precision = raw_time.get("precision")

    if type(precision) is not int:
        raise ValueError("Invalid temporal precision.")

    if precision not in {7, 8, 9, 10, 11}:
        return None

    year = extract_year(raw_time.get("time"))

    # Defer BCE interpretation until calendar conventions
    # have been explicitly established.
    if year <= 0:
        return None

    before = raw_time.get("before", 0)
    after = raw_time.get("after", 0)

    for uncertainty in (before, after):
        if type(uncertainty) is not int or uncertainty < 0:
            raise ValueError("Invalid temporal uncertainty.")

    if precision == 7:
        unit = 100
        start = ((year - 1) // 100) * 100 + 1
        end = start + 99

    elif precision == 8:
        unit = 10
        start = (year // 10) * 10
        end = start + 9

    else:
        unit = 1
        start = year
        end = year

    # Month/day uncertainty requires calendar-aware arithmetic.
    if precision in {10, 11} and (before or after):
        return None

    return YearInterval(
        start_year=start - before * unit,
        end_year=end + after * unit,
        precision=precision,
    )


def intervals_overlap(first, second):
    """Determine whether two inclusive year intervals overlap."""

    return (
        first.start_year <= second.end_year
        and second.start_year <= first.end_year
    )


def get_interval_overlap(first, second):
    """Return the shared year interval, if one exists."""

    if not intervals_overlap(first, second):
        return None

    return YearInterval(
        start_year=max(
            first.start_year,
            second.start_year,
        ),
        end_year=min(
            first.end_year,
            second.end_year,
        ),
        precision=min(
            first.precision,
            second.precision,
        ),
    )