"""Natural-language musical discovery API."""

from functools import lru_cache
from threading import Lock

from flask import Blueprint, jsonify, request

from database.connection import get_connection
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

    if set(payload) - {"query", "limit"}:
        return jsonify(error="Unknown parameters"), 400

    query = payload.get("query")
    limit = payload.get("limit", 10)

    if (
        not isinstance(query, str)
        or not query.strip()
        or len(query) > 500
    ):
        return jsonify(error="Query must contain 1-500 characters"), 400

    if type(limit) is not int or not 1 <= limit <= 20:
        return jsonify(error="Limit must be between 1 and 20"), 400

    with _model_lock:
        index, processor = load_search_model()

        if index is None:
            load_search_model.cache_clear()
            return jsonify(error="No semantic evidence available"), 503

        try:
            results = index.search(
                query.strip(),
                processor,
                limit=limit,
                song_weight=0.60,
            )
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    metadata = recording_metadata([
        row["recording_id"] for row in results
    ])

    return jsonify(
        query=query.strip(),
        searchable_recordings=len(index.recording_ids),
        experimental=True,
        results=[
            {**row, **metadata[row["recording_id"]]}
            for row in results
            if row["recording_id"] in metadata
        ],
    )
