"""Load authorized album semantic evidence from PostgreSQL."""

import hashlib

from collections import defaultdict

from database.connection import get_connection

from app.posthumous_releases import date_bounds

from ml.album_semantic_features import AlbumSemanticModel
from ml.semantic_evidence import build_recording_index

from data_pipeline.runners.generate_lyrical_semantics import (
    MODEL_ID,
    MODEL_REVISION,
    PROCESSOR_VERSION,
    DIMENSIONS,
    MAX_TOKENS,
)


def select_editions(rows):
    """Choose one complete official edition per album.

    Input rows contain album ID, release ID,
    MusicBrainz ID and raw release date.
    """

    selected = {}

    for aid, rid, mbid, raw_date in rows:

        valid = bool(raw_date and date_bounds(raw_date))

        rank = (
            not valid,
            raw_date if valid else "",
            str(mbid),
        )

        previous = selected.get(aid)

        if previous is None or rank < previous[0]:
            selected[aid] = (rank, rid)

    return {
        aid: value[1]
        for aid, value in selected.items()
    }


def prepare_recordings(rows):
    """Exclude conflicting authorized lyrical versions."""

    hashes = defaultdict(set)
    invalid = set()
    profiles = []
    pending = 0

    for rid, text, fingerprint, embedding in rows:

        hashes[rid].add(fingerprint)

        if (
            not isinstance(text, str)
            or not text.strip()
            or hashlib.sha256(
                text.encode("utf-8")
            ).hexdigest() != fingerprint
        ):
            invalid.add(rid)
            continue

        if embedding is None:
            pending += 1
            continue

        profiles.append(
            (rid, text, fingerprint, embedding)
        )

    conflicting = {
        rid for rid, values in hashes.items()
        if len(values) > 1
    }

    excluded = conflicting | invalid

    index, diagnostics = build_recording_index(
        row for row in profiles
        if row[0] not in excluded
    )

    diagnostics.update({
        "authorized_recordings": len(hashes),
        "pending_profile_rows": pending,
        "conflicting_content_recordings": len(conflicting),
        "invalid_authorized_content_recordings": len(invalid),
    })

    return index, diagnostics


def load_album_semantics(
    album_ids=None,
    *,
    min_recordings=3,
    min_coverage=0.5,
):
    """Load semantic evidence from one read-only snapshot."""

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SET TRANSACTION
                ISOLATION LEVEL REPEATABLE READ,
                READ ONLY
            """)

            if album_ids is None:
                cur.execute("""
                    SELECT album_id
                    FROM albums
                    ORDER BY album_id
                """)

                album_ids = [
                    row[0] for row in cur.fetchall()
                ]
            else:
                album_ids = list(album_ids)

            if len(set(album_ids)) != len(album_ids):
                raise ValueError("Duplicate album IDs")

            # Only editions with complete stored track lists.
            cur.execute("""
                SELECT
                    ar.album_id,
                    ar.release_id,
                    ar.musicbrainz_id,
                    ar.release_date_raw
                FROM album_releases ar
                JOIN release_recordings rr
                    USING (release_id)
                WHERE ar.album_id = ANY(%s)
                  AND LOWER(ar.status) = 'official'
                  AND ar.track_count > 0
                GROUP BY ar.release_id
                HAVING COUNT(*) = ar.track_count
            """, (album_ids,))

            editions = select_editions(cur.fetchall())

            release_to_album = {
                rid: aid
                for aid, rid in editions.items()
            }

            album_recordings = defaultdict(set)

            if release_to_album:
                cur.execute("""
                    SELECT DISTINCT
                        release_id,
                        recording_id
                    FROM release_recordings
                    WHERE release_id = ANY(%s)
                """, (list(release_to_album),))

                for release_id, recording_id in cur:
                    aid = release_to_album[release_id]

                    album_recordings[aid].add(
                        recording_id
                    )

            # Include authorized text even if its profile
            # has not yet been generated. This allows
            # detection of conflicting lyrical versions.
            cur.execute("""
                SELECT
                    rl.recording_id,
                    rl.lyrics_text,
                    rl.content_sha256,
                    sp.song_embedding
                FROM recording_lyrics rl
                LEFT JOIN lyric_semantic_profiles sp
                    ON sp.lyric_id = rl.lyric_id
                   AND sp.content_sha256 = rl.content_sha256
                   AND sp.model_name = %s
                   AND sp.model_revision = %s
                   AND sp.processor_version = %s
                   AND sp.embedding_dimensions = %s
                   AND sp.max_tokens = %s
                WHERE rl.identity_status = 'approved'
                  AND rl.rights_status = 'verified'
                  AND rl.storage_permitted
                  AND rl.analysis_permitted
                  AND rl.lyrics_text IS NOT NULL
                ORDER BY rl.recording_id, rl.lyric_id
            """, (
                MODEL_ID,
                MODEL_REVISION,
                PROCESSOR_VERSION,
                DIMENSIONS,
                MAX_TOKENS,
            ))

            recording_index, diagnostics = (
                prepare_recordings(cur)
            )

        conn.rollback()

    diagnostics.update({
        "catalog_albums": len(album_ids),
        "albums_with_complete_editions": len(editions),
        "albums_with_recordings": len(album_recordings),
    })

    if recording_index is None:
        diagnostics["albums_with_semantic_evidence"] = 0
        diagnostics["eligible_semantic_albums"] = 0

        return None, diagnostics

    model = AlbumSemanticModel(
        recording_index,
        album_ids,
        album_recordings,
        min_recordings=min_recordings,
        min_coverage=min_coverage,
    )

    diagnostics.update({
        "albums_with_semantic_evidence": sum(
            profile["usable_recordings"] > 0
            for profile in model.profiles.values()
        ),
        "eligible_semantic_albums": len(
            model.eligible_albums
        ),
    })

    return model, diagnostics
