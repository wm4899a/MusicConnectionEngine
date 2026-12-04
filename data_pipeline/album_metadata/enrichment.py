from database.connection import get_connection

from data_pipeline.album_metadata.extraction import (
    extract_release,
    extract_recordings,
    extract_release_tracks,
    extract_music_credits,
    extract_credit_instruments,
    extract_release_labels,
    extract_recording_places,
)

from data_pipeline.album_metadata.repository import (
    upsert_release,
    upsert_recording,
    upsert_release_track,
    save_release_source,
    upsert_credit_artist,
    upsert_music_credit,
    link_credit_instrument,
    upsert_record_label,
    link_release_label,
    upsert_recording_place,
    link_recording_place,
    validate_album_identity,
)

def load_verified_instruments(cur):
    """Retrieve the currently verified instrument identities."""

    cur.execute("""
        SELECT musicbrainz_id, instrument_id
        FROM instruments
    """)

    return {
        str(mbid): instrument_id
        for mbid, instrument_id in cur.fetchall()
    }

def persist_album_metadata(
    cur,
    album_id,
    data,
    provenance=None,
):
    """Persist extracted metadata within an existing transaction."""

    validate_album_identity(
        cur,
        album_id,
        data,
        provenance=provenance,
    )

    release = extract_release(data)
    recordings = extract_recordings(data)
    tracks = extract_release_tracks(data)
    credits = extract_music_credits(data)
    labels = extract_release_labels(data)
    places = extract_recording_places(data)

    if release["track_count"] != len(tracks):
        raise ValueError("Incomplete release track metadata.")

    release_id = upsert_release(
        cur, album_id, release
    )

    recording_ids = {
        recording["musicbrainz_id"]:
            upsert_recording(cur, recording)
        for recording in recordings
    }

    for track in tracks:
        upsert_release_track(
            cur,
            release_id,
            recording_ids[track["recording_musicbrainz_id"]],
            track,
        )

    artist_ids = {}
    credit_ids = {}

    for credit in credits:
        mbid = credit["artist_musicbrainz_id"]

        if mbid not in artist_ids:
            artist_ids[mbid] = upsert_credit_artist(
                cur, credit
            )

        artist_id = artist_ids[mbid]

        if credit["scope"] == "release":
            credit_id = upsert_music_credit(
                cur,
                artist_id,
                credit,
                release_id=release_id,
            )

        else:
            credit_id = upsert_music_credit(
                cur,
                artist_id,
                credit,
                recording_id=recording_ids[
                    credit["entity_musicbrainz_id"]
                ],
            )

        credit_ids[credit["credit_fingerprint"]] = credit_id

    verified_instruments = load_verified_instruments(cur)

    instrument_associations = extract_credit_instruments(
        credits,
        verified_instruments.keys(),
    )

    for association in instrument_associations:
        link_credit_instrument(
            cur,
            credit_ids[association["credit_fingerprint"]],
            verified_instruments[
                association["instrument_musicbrainz_id"]
            ],
        )

    label_ids = {}

    for label in labels:
        mbid = label["musicbrainz_id"]

        if mbid not in label_ids:
            label_ids[mbid] = upsert_record_label(
                cur, label
            )

        link_release_label(
            cur,
            release_id,
            label_ids[mbid],
            label["catalogue_number"],
        )

    place_ids = {}

    for place in places:
        mbid = place["place_musicbrainz_id"]

        if mbid not in place_ids:
            place_ids[mbid] = upsert_recording_place(
                cur, place
            )

        link_recording_place(
            cur,
            recording_ids[place["recording_musicbrainz_id"]],
            place_ids[mbid],
            place,
        )

    source_inserted = save_release_source(
        cur, release_id, data
    )

    return {
        "album_id": album_id,
        "release_id": release_id,
        "recordings": len(recording_ids),
        "tracks": len(tracks),
        "personnel": len(artist_ids),
        "credits": len(credit_ids),
        "instrument_associations": len(instrument_associations),
        "labels": len(label_ids),
        "label_associations": len(labels),
        "places": len(place_ids),
        "place_relationships": len(places),
        "source_inserted": source_inserted,
    }

def enrich_album(
    album_id,
    data,
    dry_run=True,
    provenance=None,
):
    """Import an album edition atomically."""

    with get_connection() as conn:
        try:
            with conn.cursor() as cur:
                result = persist_album_metadata(
                    cur,
                    album_id,
                    data,
                    provenance=provenance,
                )

            if dry_run:
                conn.rollback()
            else:
                conn.commit()

            return {
                **result,
                "dry_run": dry_run,
            }

        except Exception:
            conn.rollback()
            raise