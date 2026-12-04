"""Shared external identity validation for MusicBrainz entities."""

import re

from collections import defaultdict
from urllib.parse import urlsplit


WIKIDATA_QID_PATTERN = re.compile(
    r"Q[1-9][0-9]*\Z"
)

WIKIDATA_PATH_PATTERN = re.compile(
    r"/(?:wiki|entity)/(Q[1-9][0-9]*)/?\Z"
)


def validate_wikidata_id(qid):
    """Validate a canonical Wikidata entity identifier."""
    if not isinstance(qid, str):
        raise ValueError("Wikidata ID must be a string")

    if not WIKIDATA_QID_PATTERN.fullmatch(qid):
        raise ValueError(f"Invalid Wikidata ID: {qid}")

    return qid


def extract_wikidata_id(url):
    """Extract a QID from a supported Wikidata entity URL."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Invalid Wikidata URL")

    parsed = urlsplit(url)

    if (
        parsed.scheme not in ("http", "https")
        or parsed.hostname not in (
            "wikidata.org",
            "www.wikidata.org",
        )
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"Invalid Wikidata URL: {url}")

    match = WIKIDATA_PATH_PATTERN.fullmatch(
        parsed.path
    )

    if match is None:
        raise ValueError(f"Invalid Wikidata URL: {url}")

    return validate_wikidata_id(match.group(1))


def partition_identity_mappings(pairs):
    """Separate unambiguous identity mappings from conflicts."""
    entity_qids = defaultdict(set)
    qid_entities = defaultdict(set)

    for entity_id, qid in pairs:
        validate_wikidata_id(qid)

        entity_qids[entity_id].add(qid)
        qid_entities[qid].add(entity_id)

    accepted = {}
    deferred = {}

    for entity_id, qids in entity_qids.items():
        reasons = []

        if len(qids) > 1:
            reasons.append("multiple_qids")

        if any(
            len(qid_entities[qid]) > 1
            for qid in qids
        ):
            reasons.append("shared_qid")

        if reasons:
            deferred[entity_id] = {
                "qids": sorted(qids),
                "reasons": reasons,
            }
            continue

        accepted[entity_id] = next(iter(qids))

    return accepted, deferred