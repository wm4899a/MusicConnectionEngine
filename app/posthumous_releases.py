"""Conservative temporal comparisons for posthumous releases."""

import calendar
import re

from datetime import date


def date_bounds(value):
    """Convert a partial ISO date into an inclusive date interval."""

    if not isinstance(value, str):
        return None

    if not re.fullmatch(r"\d{4}(-\d{2}){0,2}", value):
        return None

    parts = [int(part) for part in value.split("-")]

    try:
        year = parts[0]

        if len(parts) == 1:
            return date(year, 1, 1), date(year, 12, 31)

        month = parts[1]

        if len(parts) == 2:
            last_day = calendar.monthrange(year, month)[1]

            return (
                date(year, month, 1),
                date(year, month, last_day),
            )

        exact = date(year, month, parts[2])

        return exact, exact

    except ValueError:
        return None


def compare_release_to_death(release_date, death_date):
    """Compare date intervals without inventing missing precision."""

    release = date_bounds(release_date)
    death = date_bounds(death_date)

    if release is None or death is None:
        return "unknown"

    if release[0] > death[1]:
        return "after_death"

    if release[1] < death[0]:
        return "before_death"

    return "uncertain"


def classify_artist_release(
    release_date,
    artist_type,
    life_span,
):
    """Classify release timing using original artist evidence."""

    if artist_type != "Person":
        return "not_applicable"

    if not isinstance(life_span, dict):
        return "unknown"

    if life_span.get("ended") is not True:
        return "unknown"

    return compare_release_to_death(
        release_date,
        life_span.get("end"),
    )
