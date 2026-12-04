"""Validate stored recording-level semantic evidence."""

import hashlib
from collections import Counter

import numpy as np

from ml.lyrical_similarity import LyricalSimilarityIndex


EMBEDDING_DIMENSIONS = 384


def build_recording_index(rows):
    """Build a recording index from authorized profile rows.

    Rows contain recording ID, lyrical text, content fingerprint
    and the normalized song embedding.

    Authorization and model compatibility must be enforced
    by the database query supplying these rows.
    """

    accepted = {}
    invalid = set()
    conflicting = set()
    diagnostics = Counter()

    for recording_id, text, fingerprint, embedding in rows:
        diagnostics["source_rows"] += 1

        if (
            not isinstance(text, str)
            or not text.strip()
            or hashlib.sha256(
                text.encode("utf-8")
            ).hexdigest() != fingerprint
        ):
            invalid.add(recording_id)
            diagnostics["invalid_content"] += 1
            continue

        try:
            vector = np.asarray(
                embedding, dtype=np.float32
            )
        except (TypeError, ValueError, OverflowError):
            invalid.add(recording_id)
            diagnostics["invalid_embedding"] += 1
            continue

        if (
            vector.shape != (EMBEDDING_DIMENSIONS,)
            or not np.isfinite(vector).all()
            or not np.isclose(
                np.linalg.norm(vector),
                1.0,
                atol=1e-5,
            )
        ):
            invalid.add(recording_id)
            diagnostics["invalid_embedding"] += 1
            continue

        if recording_id in accepted:
            previous_hash, previous_vector = accepted[
                recording_id
            ]

            if (
                fingerprint != previous_hash
                or not np.allclose(
                    vector,
                    previous_vector,
                    rtol=0,
                    atol=1e-6,
                )
            ):
                conflicting.add(recording_id)
            else:
                diagnostics["duplicate_profiles"] += 1

            continue

        accepted[recording_id] = (
            fingerprint,
            vector,
        )

    excluded = invalid | conflicting

    recording_ids = sorted(
        set(accepted) - excluded
    )

    diagnostics["invalid_recordings"] = len(invalid)
    diagnostics["conflicting_recordings"] = len(conflicting)
    diagnostics["excluded_recordings"] = len(excluded)
    diagnostics["accepted_recordings"] = len(recording_ids)

    if not recording_ids:
        return None, dict(diagnostics)

    matrix = np.stack([
        accepted[rid][1]
        for rid in recording_ids
    ])

    return (
        LyricalSimilarityIndex(
            recording_ids,
            matrix,
        ),
        dict(diagnostics),
    )
