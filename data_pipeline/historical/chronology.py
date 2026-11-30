import re
from datetime import date


def extract_release_year(
    release_date=None,
    release_date_raw=None,
    max_year=None,
):
    """Extract a valid release year without inventing date precision."""

    if max_year is None:
        max_year = date.today().year

    if isinstance(release_date, date):

        year = release_date.year

        if 1 <= year <= max_year:
            return year

        return None

    if not isinstance(release_date_raw, str):
        return None

    raw = release_date_raw.strip()

    match = re.fullmatch(
        r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?",
        raw,
    )

    if match is None:
        return None

    year = int(match.group(1))
    month = match.group(2)
    day = match.group(3)

    if not 1 <= year <= max_year:
        return None

    try:
        date(
            year,
            int(month) if month else 1,
            int(day) if day else 1,
        )

    except ValueError:
        return None

    return year