import hashlib
import json

def extract_release(data):
    """Extract normalized release-level metadata."""

    media = data.get("media") or []

    return {
        "musicbrainz_id": data["id"],
        "title": data["title"],
        "release_date_raw": data.get("date") or None,
        "country": data.get("country") or None,
        "status": data.get("status") or None,
        "track_count": sum(
            medium.get("track-count")
            if medium.get("track-count") is not None
            else len(medium.get("tracks") or [])
            for medium in media
        ),
    }


def extract_recordings(data):
    """Extract unique recordings across all release media."""

    recordings = {}

    for medium in data.get("media") or []:
        for track in medium.get("tracks") or []:

            recording = track.get("recording") or {}
            mbid = recording.get("id")

            if not mbid:
                continue

            recordings[mbid] = {
                "musicbrainz_id": mbid,
                "title": recording["title"],
                "length_ms": recording.get("length"),
                "disambiguation": (
                    recording.get("disambiguation") or None
                ),
            }

    return list(recordings.values())


def extract_release_tracks(data):
    """Preserve recording membership and track ordering."""

    tracks = []

    for medium in data.get("media") or []:

        for track in medium.get("tracks") or []:

            recording = track.get("recording") or {}

            if not recording.get("id"):
                continue

            tracks.append({
                "recording_musicbrainz_id": recording["id"],
                "medium_position": medium["position"],
                "track_position": track["position"],
                "track_number": track.get("number"),
                "track_title": track.get("title"),
                "medium_format": medium.get("format"),
            })

    return tracks

def build_fingerprint(data):
    """Generate a deterministic identifier for a relationship."""

    serialized = json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()

def extract_personnel_relationships(
    relationships,
    scope,
    entity_id,
):
    """Extract personnel credits from one release or recording."""

    if scope not in {"release", "recording"}:
        raise ValueError("Invalid credit scope.")

    credits = {}

    for relation in relationships:

        artist = relation.get("artist") or {}

        if not artist.get("id"):
            continue

        role = relation.get("type")

        if not role:
            continue

        attributes = {
            "names": sorted(
                relation.get("attributes") or []
            ),
            "ids": relation.get("attribute-ids") or {},
            "values": relation.get("attribute-values") or {},
            "credits": relation.get("attribute-credits") or {},
        }

        credit = {
            "scope": scope,
            "entity_musicbrainz_id": entity_id,
            "artist_musicbrainz_id": artist["id"],
            "artist_name": artist["name"],
            "artist_type": artist.get("type"),
            "artist_country": artist.get("country"),
            "role": role,
            "relationship_type_id": relation.get("type-id"),
            "credited_as": relation.get("target-credit") or None,
            "begin_date_raw": relation.get("begin") or None,
            "end_date_raw": relation.get("end") or None,
            "attributes": attributes,
            "source_name": "MusicBrainz",
            "source_url": (
                f"https://musicbrainz.org/{scope}/{entity_id}"
            ),
        }

        identity = {
            key: credit[key]
            for key in (
                "scope",
                "entity_musicbrainz_id",
                "artist_musicbrainz_id",
                "role",
                "relationship_type_id",
                "credited_as",
                "begin_date_raw",
                "end_date_raw",
                "attributes",
            )
        }

        fingerprint = build_fingerprint(identity)

        credit["credit_fingerprint"] = fingerprint

        credits[fingerprint] = credit

    return list(credits.values())

def extract_music_credits(data):
    """Extract deduplicated release and recording personnel credits."""

    credits = {}

    release_credits = extract_personnel_relationships(
        data.get("relations") or [],
        scope="release",
        entity_id=data["id"],
    )

    for credit in release_credits:
        credits[credit["credit_fingerprint"]] = credit

    for medium in data.get("media") or []:
        for track in medium.get("tracks") or []:

            recording = track.get("recording") or {}

            if not recording.get("id"):
                continue

            recording_credits = extract_personnel_relationships(
                recording.get("relations") or [],
                scope="recording",
                entity_id=recording["id"],
            )

            for credit in recording_credits:
                credits[credit["credit_fingerprint"]] = credit

    return list(credits.values())

def extract_instrument_candidates(credits):
    """Collect potential instrument identities from personnel credits."""

    candidates = {}

    for credit in credits:

        if credit["role"] != "instrument":
            continue

        for name, mbid in credit["attributes"]["ids"].items():

            if not mbid:
                continue

            candidates[mbid] = {
                "musicbrainz_id": mbid,
                "name": name,
            }

    return list(candidates.values())


def extract_credit_instruments(credits, verified_instrument_ids):
    """Associate credits with verified instrument identities."""

    associations = {}

    verified_ids = {
        str(mbid) for mbid in verified_instrument_ids
    }

    for credit in credits:

        if credit["role"] != "instrument":
            continue

        for mbid in credit["attributes"]["ids"].values():

            if str(mbid) not in verified_ids:
                continue

            fingerprint = credit["credit_fingerprint"]

            associations[(fingerprint, mbid)] = {
                "credit_fingerprint": fingerprint,
                "instrument_musicbrainz_id": mbid,
            }

    return list(associations.values())

def extract_release_labels(data):
    """Extract record labels and edition-specific catalogue numbers."""

    labels = {}

    for entry in data.get("label-info") or []:

        label = entry.get("label") or {}

        mbid = label.get("id")
        name = label.get("name")

        if not mbid or not name:
            continue

        catalogue_number = entry.get("catalog-number") or ""

        labels[(mbid, catalogue_number)] = {
            "musicbrainz_id": mbid,
            "name": name,
            "catalogue_number": catalogue_number,
        }

    return list(labels.values())

def extract_recording_places(data):
    """Extract recording-level place relationships."""

    places = {}

    for medium in data.get("media") or []:
        for track in medium.get("tracks") or []:

            recording = track.get("recording") or {}
            recording_mbid = recording.get("id")

            if not recording_mbid:
                continue

            for relation in recording.get("relations") or []:

                place = relation.get("place") or {}
                place_mbid = place.get("id")
                relationship_type = relation.get("type")

                if not place_mbid or not relationship_type:
                    continue

                record = {
                    "recording_musicbrainz_id": recording_mbid,
                    "place_musicbrainz_id": place_mbid,
                    "place_name": place["name"],
                    "place_type": place.get("type"),
                    "address": place.get("address"),
                    "relationship_type": relationship_type,
                    "begin_date_raw": relation.get("begin") or None,
                    "end_date_raw": relation.get("end") or None,
                    "source_name": "MusicBrainz",
                    "source_url": (
                        f"https://musicbrainz.org/recording/"
                        f"{recording_mbid}"
                    ),
                }

                identity = {
                    key: record[key]
                    for key in (
                        "recording_musicbrainz_id",
                        "place_musicbrainz_id",
                        "relationship_type",
                        "begin_date_raw",
                        "end_date_raw",
                    )
                }

                fingerprint = build_fingerprint(identity)

                record["relationship_fingerprint"] = fingerprint

                places[fingerprint] = record

    return list(places.values())