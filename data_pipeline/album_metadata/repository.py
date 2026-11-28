from psycopg.types.json import Jsonb

def upsert_release(cur, album_id, release):
    """Insert or update an album release."""

    cur.execute("""
        INSERT INTO album_releases (
            album_id,
            musicbrainz_id,
            title,
            release_date_raw,
            country,
            status,
            track_count
        )
        VALUES (
            %(album_id)s,
            %(musicbrainz_id)s,
            %(title)s,
            %(release_date_raw)s,
            %(country)s,
            %(status)s,
            %(track_count)s
        )
        ON CONFLICT (musicbrainz_id)
        DO UPDATE SET
            title = EXCLUDED.title,
            release_date_raw = EXCLUDED.release_date_raw,
            country = EXCLUDED.country,
            status = EXCLUDED.status,
            track_count = EXCLUDED.track_count,
            updated_at = CURRENT_TIMESTAMP
        WHERE album_releases.album_id = EXCLUDED.album_id
        RETURNING release_id
    """, {
        **release,
        "album_id": album_id,
    })

    result = cur.fetchone()

    if result is None:
        raise ValueError(
            "Release already belongs to a different album."
        )

    return result[0]

def upsert_recording(cur, recording):
    """Insert or update a uniquely identified recording."""

    cur.execute("""
        INSERT INTO recordings (
            musicbrainz_id,
            title,
            length_ms,
            disambiguation
        )
        VALUES (
            %(musicbrainz_id)s,
            %(title)s,
            %(length_ms)s,
            %(disambiguation)s
        )
        ON CONFLICT (musicbrainz_id)
        DO UPDATE SET
            title = EXCLUDED.title,
            length_ms = COALESCE(
                EXCLUDED.length_ms,
                recordings.length_ms
            ),
            disambiguation = COALESCE(
                EXCLUDED.disambiguation,
                recordings.disambiguation
            ),
            updated_at = CURRENT_TIMESTAMP
        RETURNING recording_id
    """, recording)

    return cur.fetchone()[0]

def upsert_release_track(
    cur,
    release_id,
    recording_id,
    track,
):
    """Insert or update a recording's position within a release."""

    cur.execute("""
        INSERT INTO release_recordings (
            release_id,
            recording_id,
            medium_position,
            track_position,
            track_number,
            track_title,
            medium_format
        )
        VALUES (
            %(release_id)s,
            %(recording_id)s,
            %(medium_position)s,
            %(track_position)s,
            %(track_number)s,
            %(track_title)s,
            %(medium_format)s
        )
        ON CONFLICT (
            release_id,
            medium_position,
            track_position
        )
        DO UPDATE SET
            recording_id = EXCLUDED.recording_id,
            track_number = EXCLUDED.track_number,
            track_title = EXCLUDED.track_title,
            medium_format = EXCLUDED.medium_format
    """, {
        **track,
        "release_id": release_id,
        "recording_id": recording_id,
    })

def save_release_source(cur, release_id, data):
    """Preserve raw metadata without duplicating identical responses."""

    cur.execute("""
        INSERT INTO release_source_records (
            release_id,
            source_name,
            external_id,
            raw_data
        )
        SELECT %s, %s, %s, %s
        WHERE NOT EXISTS (
            SELECT 1
            FROM release_source_records
            WHERE release_id = %s
              AND source_name = %s
              AND external_id = %s
              AND raw_data = %s
        )
    """, (
        release_id,
        "MusicBrainz",
        data["id"],
        Jsonb(data),
        release_id,
        "MusicBrainz",
        data["id"],
        Jsonb(data),
    ))

    return cur.rowcount > 0

def upsert_credit_artist(cur, credit):
    """Resolve or create an artist using a verified MusicBrainz ID."""

    cur.execute("""
        INSERT INTO artists (
            musicbrainz_id,
            name,
            artist_type,
            country
        )
        VALUES (
            %(artist_musicbrainz_id)s,
            %(artist_name)s,
            %(artist_type)s,
            %(artist_country)s
        )
        ON CONFLICT (musicbrainz_id)
        DO UPDATE SET
            artist_type = COALESCE(
                artists.artist_type,
                EXCLUDED.artist_type
            ),
            country = COALESCE(
                artists.country,
                EXCLUDED.country
            ),
            updated_at = CURRENT_TIMESTAMP
        RETURNING artist_id
    """, credit)

    return cur.fetchone()[0]

def upsert_music_credit(
    cur,
    artist_id,
    credit,
    release_id=None,
    recording_id=None,
):
    """Persist a uniquely identified personnel credit."""

    scope = credit["scope"]

    if scope == "release":
        if release_id is None or recording_id is not None:
            raise ValueError("Invalid release credit scope.")

    elif scope == "recording":
        if recording_id is None or release_id is not None:
            raise ValueError("Invalid recording credit scope.")

    else:
        raise ValueError("Unknown credit scope.")

    cur.execute("""
        INSERT INTO music_credits (
            artist_id,
            release_id,
            recording_id,
            role,
            relationship_type_id,
            credited_as,
            begin_date_raw,
            end_date_raw,
            attributes,
            source_name,
            source_url,
            credit_fingerprint
        )
        VALUES (
            %(artist_id)s,
            %(release_id)s,
            %(recording_id)s,
            %(role)s,
            %(relationship_type_id)s,
            %(credited_as)s,
            %(begin_date_raw)s,
            %(end_date_raw)s,
            %(attributes)s,
            %(source_name)s,
            %(source_url)s,
            %(credit_fingerprint)s
        )
        ON CONFLICT (credit_fingerprint)
        DO NOTHING
        RETURNING credit_id
    """, {
        **credit,
        "artist_id": artist_id,
        "release_id": release_id,
        "recording_id": recording_id,
        "attributes": Jsonb(credit["attributes"]),
    })

    result = cur.fetchone()

    if result is not None:
        return result[0]

    cur.execute("""
        SELECT credit_id
        FROM music_credits
        WHERE credit_fingerprint = %s
    """, (credit["credit_fingerprint"],))

    return cur.fetchone()[0]

def upsert_instrument(cur, instrument):
    """Insert or update a verified instrument identity."""

    cur.execute("""
        INSERT INTO instruments (
            musicbrainz_id,
            name,
            instrument_type,
            description
        )
        VALUES (
            %(musicbrainz_id)s,
            %(name)s,
            %(instrument_type)s,
            %(description)s
        )
        ON CONFLICT (musicbrainz_id)
        DO UPDATE SET
            name = EXCLUDED.name,
            instrument_type = COALESCE(
                EXCLUDED.instrument_type,
                instruments.instrument_type
            ),
            description = COALESCE(
                EXCLUDED.description,
                instruments.description
            ),
            updated_at = CURRENT_TIMESTAMP
        RETURNING instrument_id
    """, instrument)

    return cur.fetchone()[0]

def upsert_instrument_relationship(
    cur,
    source_id,
    target_id,
    relationship_type,
    source_url=None,
):
    """Persist a normalized instrument relationship."""

    if source_id == target_id:
        raise ValueError(
            "Instrument cannot relate to itself."
        )

    if relationship_type == "related_to":
        source_id, target_id = sorted(
            (source_id, target_id)
        )

    cur.execute("""
        INSERT INTO instrument_relationships (
            source_instrument_id,
            target_instrument_id,
            relationship_type,
            source_name,
            source_url
        )
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (
            source_instrument_id,
            target_instrument_id,
            relationship_type
        )
        DO NOTHING
    """, (
        source_id,
        target_id,
        relationship_type,
        "MusicBrainz",
        source_url,
    ))

    return cur.rowcount > 0

def link_credit_instrument(
    cur,
    credit_id,
    instrument_id,
):
    """Associate a personnel credit with a verified instrument."""

    cur.execute("""
        INSERT INTO music_credit_instruments (
            credit_id,
            instrument_id
        )
        VALUES (%s, %s)
        ON CONFLICT (
            credit_id,
            instrument_id
        )
        DO NOTHING
    """, (
        credit_id,
        instrument_id,
    ))

    return cur.rowcount > 0

def upsert_record_label(cur, label):
    """Insert or update a canonical record label."""

    cur.execute("""
        INSERT INTO record_labels (
            musicbrainz_id,
            name
        )
        VALUES (
            %(musicbrainz_id)s,
            %(name)s
        )
        ON CONFLICT (musicbrainz_id)
        DO UPDATE SET
            name = EXCLUDED.name
        RETURNING label_id
    """, label)

    return cur.fetchone()[0]


def link_release_label(cur, release_id, label_id, catalogue_number=""):
    """Associate a record label with a specific release."""

    cur.execute("""
        INSERT INTO release_labels (
            release_id,
            label_id,
            catalogue_number
        )
        VALUES (%s, %s, %s)
        ON CONFLICT (
            release_id,
            label_id,
            catalogue_number
        )
        DO NOTHING
    """, (
        release_id,
        label_id,
        catalogue_number or "",
    ))

    return cur.rowcount > 0

def upsert_recording_place(cur, place):
    """Insert or update a verified recording place identity."""

    cur.execute("""
        INSERT INTO recording_places (
            musicbrainz_id,
            name,
            place_type,
            address
        )
        VALUES (
            %(place_musicbrainz_id)s,
            %(place_name)s,
            %(place_type)s,
            %(address)s
        )
        ON CONFLICT (musicbrainz_id)
        DO UPDATE SET
            name = EXCLUDED.name,
            place_type = COALESCE(
                EXCLUDED.place_type,
                recording_places.place_type
            ),
            address = COALESCE(
                EXCLUDED.address,
                recording_places.address
            )
        RETURNING place_id
    """, place)

    return cur.fetchone()[0]


def link_recording_place(
    cur,
    recording_id,
    place_id,
    relationship,
):
    """Persist a recording's relationship to a place."""

    cur.execute("""
        INSERT INTO recording_place_relationships (
            recording_id,
            place_id,
            relationship_type,
            begin_date_raw,
            end_date_raw,
            source_name,
            source_url,
            relationship_fingerprint
        )
        VALUES (
            %(recording_id)s,
            %(place_id)s,
            %(relationship_type)s,
            %(begin_date_raw)s,
            %(end_date_raw)s,
            %(source_name)s,
            %(source_url)s,
            %(relationship_fingerprint)s
        )
        ON CONFLICT (relationship_fingerprint)
        DO NOTHING
    """, {
        **relationship,
        "recording_id": recording_id,
        "place_id": place_id,
    })

    return cur.rowcount > 0

def validate_album_identity(
    cur,
    album_id,
    data,
    provenance=None,
):
    """Validate direct or cached release-group identity."""

    cur.execute("""
        SELECT musicbrainz_id
        FROM albums
        WHERE album_id = %s
    """, (album_id,))

    result = cur.fetchone()

    if result is None:
        raise ValueError(
            f"Album {album_id} does not exist."
        )

    if result[0] is None:
        raise ValueError(
            f"Album {album_id} lacks a MusicBrainz identity."
        )

    expected_group = str(result[0])

    explicit_group = (
        data.get("release-group") or {}
    ).get("id")

    # Prefer direct source identity when available.
    if explicit_group:
        if explicit_group != expected_group:
            raise ValueError(
                f"Release-group mismatch for album {album_id}."
            )

        return True

    # Cached pilot provenance fallback.
    if provenance is None:
        raise ValueError(
            "Missing release-group identity and cached provenance."
        )

    sample = provenance["sample"]
    pilot_result = provenance["result"]
    editions = provenance["editions"]

    if (
        str(sample["album_id"]) != str(album_id)
        or str(pilot_result["album_id"]) != str(album_id)
    ):
        raise ValueError("Provenance album ID mismatch.")

    if (
        sample["musicbrainz_id"] != expected_group
        or pilot_result["musicbrainz_id"] != expected_group
    ):
        raise ValueError("Provenance release-group mismatch.")

    if pilot_result["status"] != "success":
        raise ValueError("Unsuccessful pilot retrieval.")

    release_mbid = data["id"]

    if pilot_result["release_id"] != release_mbid:
        raise ValueError("Selected release identity mismatch.")

    matches = [
        release
        for release in editions.get("releases", [])
        if release.get("id") == release_mbid
    ]

    if len(matches) != 1:
        raise ValueError(
            "Release missing or duplicated in edition evidence."
        )

    if matches[0]["title"] != data["title"]:
        raise ValueError("Edition title mismatch.")

    return True
