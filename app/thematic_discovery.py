"""Natural-language musical discovery API."""

import os
from functools import lru_cache
from threading import Lock

from flask import Blueprint, jsonify, request

from database.connection import get_connection
from app.thematic_filters import matching_recordings
from ml.thematic_search_loader import load_thematic_search
from ml.lyrical_model_cache import get_lyrical_model
from ml.lyrical_semantics import (
    LyricalSemanticProcessor,
    MODEL_ID,
    MODEL_REVISION,
)


thematic_discovery_bp = Blueprint(
    "thematic_discovery",
    __name__,
    url_prefix="/api/discovery/themes",
)

_model_lock = Lock()


@lru_cache(maxsize=1)
def load_search_model():
    index, diagnostics = load_thematic_search()

    if index is None:
        return None, None

    processor = LyricalSemanticProcessor(
        get_lyrical_model(
            MODEL_ID,
            revision=MODEL_REVISION,
            local_files_only=True,
        ),
        max_tokens=256,
    )

    return index, processor


def recording_metadata(ids):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")

            cur.execute("""
                SELECT
                    r.recording_id,
                    r.title,
                    ARRAY_AGG(DISTINCT ar.name)
                        FILTER (WHERE ar.name IS NOT NULL)
                FROM recordings r
                LEFT JOIN release_recordings rr
                    USING (recording_id)
                LEFT JOIN album_releases rel
                    USING (release_id)
                LEFT JOIN artist_albums aa
                    ON aa.album_id = rel.album_id
                LEFT JOIN artists ar
                    ON ar.artist_id = aa.artist_id
                WHERE r.recording_id = ANY(%s)
                GROUP BY r.recording_id, r.title
            """, (ids,))

            metadata = {
                rid: {
                    "title": title,
                    "associated_artists": sorted(artists or []),
                }
                for rid, title, artists in cur
            }

        conn.rollback()

    return metadata


@thematic_discovery_bp.post("/search")
def search():
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(error="JSON object required"), 400

    if set(payload) - {"query", "limit", "offset", "decade", "genre_id"}:
        return jsonify(error="Unknown parameters"), 400

    query = payload.get("query")
    limit = payload.get("limit", 10)
    offset = payload.get("offset", 0)
    decade = payload.get("decade")
    genre_id = payload.get("genre_id")

    if decade is not None and (
        type(decade) is not int
        or not 1800 <= decade <= 2090
        or decade % 10 != 0
    ):
        return jsonify(error="Invalid decade"), 400

    if genre_id is not None and (
        type(genre_id) is not int
        or not 1 <= genre_id <= 9223372036854775807
    ):
        return jsonify(error="Invalid genre"), 400

    if type(offset) is not int or offset < 0:
        return jsonify(error="Invalid offset"), 400

    if (
        not isinstance(query, str)
        or not query.strip()
        or len(query) > 500
    ):
        return jsonify(error="Query must contain 1-500 characters"), 400

    if type(limit) is not int or not 1 <= limit <= 50:
        return jsonify(error="Limit must be between 1 and 50"), 400

    allowed = matching_recordings(
        decade=decade,
        genre_id=genre_id,
    )

    if os.getenv("MCE_THEMATIC_BACKEND") == "pgvector":
        from flask import current_app
        from ml.hosted_thematic_search import search_hosted

        with _model_lock:
            try:
                results, searchable, eligible, candidates = search_hosted(
                    query.strip(), limit, offset, allowed
                )
            except ValueError as exc:
                return jsonify(error=str(exc)), 400
            except Exception:
                current_app.logger.exception("Hosted thematic search failed")
                return jsonify(error="Semantic search temporarily unavailable"), 503

        metadata = recording_metadata([
            row["recording_id"] for row in results
        ])

        return jsonify(
            query=query.strip(),
            searchable_recordings=searchable,
            eligible_recordings=eligible,
            candidate_pool_recordings=candidates,
            retrieval_strategy="two_stage_semantic_retrieval",
            limit=limit,
            offset=offset,
            filters={"decade": decade, "genre_id": genre_id},
            has_more=offset + limit < candidates,
            experimental=True,
            results=[
                {**row, **metadata[row["recording_id"]]}
                for row in results
                if row["recording_id"] in metadata
            ],
        )

    with _model_lock:
        index, processor = load_search_model()

        if index is None:
            load_search_model.cache_clear()
            return jsonify(error="No semantic evidence available"), 503

        eligible = (
            len(index.recording_ids)
            if allowed is None
            else sum(
                rid in allowed
                for rid in index.recording_ids
            )
        )

        filter_options = (
            {} if allowed is None
            else {"allowed_recording_ids": allowed}
        )

        try:
            results = index.search(
                query.strip(),
                processor,
                limit=limit,
                offset=offset,
                song_weight=0.60,
                **filter_options,
            )
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    metadata = recording_metadata([
        row["recording_id"] for row in results
    ])

    return jsonify(
        query=query.strip(),
        searchable_recordings=len(index.recording_ids),
        limit=limit,
        offset=offset,
        eligible_recordings=eligible,
        filters={"decade": decade, "genre_id": genre_id},
        has_more=offset + limit < eligible,
        experimental=True,
        results=[
            {**row, **metadata[row["recording_id"]]}
            for row in results
            if row["recording_id"] in metadata
        ],
    )


@thematic_discovery_bp.get("/filters")
def available_filters():
    from app.thematic_filters import filter_options

    return jsonify(filter_options())
