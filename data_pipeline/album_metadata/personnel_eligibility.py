"""Eligibility validation for newly imported musical personnel."""

from uuid import UUID


DEFERRED_ARTIST_TYPES = {"Character", "Other"}

PLACEHOLDER_NAMES = {
    "[unknown]",
    "[anonymous]",
    "[no artist]",
    "[various artists]",
    "[data]",
}


def personnel_eligibility(credit):
    """Return an eligibility decision and its reason."""

    mbid = credit.get("artist_musicbrainz_id")
    name = credit.get("artist_name")
    artist_type = credit.get("artist_type")

    try:
        UUID(str(mbid))
    except (ValueError, TypeError, AttributeError):
        return False, "invalid_musicbrainz_id"

    if not isinstance(name, str) or not name.strip():
        return False, "missing_artist_name"

    if name.strip().casefold() in PLACEHOLDER_NAMES:
        return False, "placeholder_identity"

    if artist_type in DEFERRED_ARTIST_TYPES:
        return False, "artist_type_requires_review"

    return True, "eligible"