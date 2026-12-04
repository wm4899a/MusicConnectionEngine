"""Load validated lyrical profiles for corpus-wide thematic search."""

from collections import defaultdict

import numpy as np

from database.connection import get_connection

from ml.album_semantic_loader import prepare_recordings

from ml.thematic_search import ThematicSearchIndex

from data_pipeline.runners.generate_lyrical_semantics import (
    MODEL_ID,
    MODEL_REVISION,
    PROCESSOR_VERSION,
    DIMENSIONS,
    MAX_TOKENS,
    validate_profile,
)


def build_search_index(rows):
    """Validate complete song and section profiles."""

    rows = list(rows)

    recording_index, diagnostics = prepare_recordings(
        (rid, text, fingerprint, song)
        for rid, text, fingerprint, song, sections,
        counts, section_count in rows
    )

    accepted = (
        set(recording_index.recording_ids)
        if recording_index is not None else set()
    )

    profiles = {}
    invalid = set()
    conflicting = set()

    for row in rows:

        (
            rid,
            text,
            fingerprint,
            song,
            sections,
            counts,
            section_count,
        ) = row

        if rid not in accepted or song is None:
            continue

        try:
            validate_profile({
                "song_embedding": song,
                "section_embeddings": sections,
                "section_token_counts": counts,
                "section_count": section_count,
            })

            profile = {
                "song_embedding": np.asarray(
                    song, dtype=np.float32
                ),
                "section_embeddings": np.asarray(
                    sections, dtype=np.float32
                ),
                "section_token_counts": np.asarray(counts),
            }

        except (ValueError, TypeError, OverflowError):
            invalid.add(rid)
            continue

        if rid in profiles:

            previous = profiles[rid]

            same = all(
                previous[key].shape == profile[key].shape
                and np.allclose(
                    previous[key],
                    profile[key],
                    atol=1e-6,
                    rtol=0,
                )
                for key in profile
            )

            if not same:
                conflicting.add(rid)

            continue

        profiles[rid] = profile

    excluded = invalid | conflicting

    profiles = {
        rid: profile
        for rid, profile in profiles.items()
        if rid not in excluded
    }

    diagnostics.update({
        "invalid_section_profile_recordings": len(invalid),
        "conflicting_section_profile_recordings": len(conflicting),
        "searchable_recordings": len(profiles),
        "searchable_sections": sum(
            len(profile["section_embeddings"])
            for profile in profiles.values()
        ),
    })

    if not profiles:
        return None, diagnostics

    return ThematicSearchIndex(profiles), diagnostics


def load_thematic_search():
    """Load one consistent read-only semantic corpus snapshot."""

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SET TRANSACTION
                ISOLATION LEVEL REPEATABLE READ,
                READ ONLY
            """)

            cur.execute("""
                SELECT
                    rl.recording_id,
                    rl.lyrics_text,
                    rl.content_sha256,
                    sp.song_embedding,
                    sp.section_embeddings,
                    sp.section_token_counts,
                    sp.section_count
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

            rows = cur.fetchall()

        conn.rollback()

    return build_search_index(rows)
