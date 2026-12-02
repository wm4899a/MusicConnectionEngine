"""Shared normalization for MusicBrainz entity aliases."""

from datetime import datetime
from unicodedata import normalize

from data_pipeline.album_metadata.import_bulk_metadata import decode


def normalize_alias_name(name):
    """Create a Unicode-aware search key."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Alias name must be nonempty")

    return normalize("NFKC", name).strip().casefold()


def parse_optional_integer(value):
    """Preserve missing numeric source values."""
    if value == r"\N":
        return None

    return int(value)


def parse_boolean(value):
    """Parse a PostgreSQL boolean from a bulk source."""
    if value == "t":
        return True

    if value == "f":
        return False

    raise ValueError(f"Invalid source boolean: {value}")


def parse_timestamp(value):
    """Parse a source timestamp without losing timezone information."""
    if value == r"\N":
        return None

    result = datetime.fromisoformat(value)

    if result.tzinfo is None:
        raise ValueError("Source timestamp must include timezone")

    return result


def parse_partial_date(year, month, day):
    """Preserve partial historical dates."""
    year = parse_optional_integer(year)
    month = parse_optional_integer(month)
    day = parse_optional_integer(day)

    if month is not None and not 1 <= month <= 12:
        raise ValueError("Invalid month")

    if day is not None and not 1 <= day <= 31:
        raise ValueError("Invalid day")

    return year, month, day


def normalize_alias(row, alias_types):
    """Normalize a MusicBrainz entity alias source record."""
    if len(row) != 16:
        raise ValueError("Unexpected alias column count")

    name = decode(row[2])
    sort_name = decode(row[7])

    if not sort_name or not sort_name.strip():
        raise ValueError("Alias sort name must be nonempty")

    source_type = row[6]

    if source_type == r"\N":
        alias_type = None
    else:
        if source_type not in alias_types:
            raise ValueError(
                f"Unknown alias type: {source_type}"
            )

        alias_type = alias_types[source_type]

    begin = parse_partial_date(*row[8:11])
    end = parse_partial_date(*row[11:14])

    ended = parse_boolean(row[15])

    if not ended and any(value is not None for value in end):
        raise ValueError(
            "End date requires ended status"
        )

    return {
        "source_alias_id": int(row[0]),
        "source_entity_id": int(row[1]),
        "name": name,
        "sort_name": sort_name,
        "normalized_name": normalize_alias_name(name),
        "locale": decode(row[3]),
        "alias_type": alias_type,
        "primary_for_locale": parse_boolean(row[14]),
        "ended": ended,
        "begin_date_year": begin[0],
        "begin_date_month": begin[1],
        "begin_date_day": begin[2],
        "end_date_year": end[0],
        "end_date_month": end[1],
        "end_date_day": end[2],
        "source_last_updated": parse_timestamp(row[5]),
    }