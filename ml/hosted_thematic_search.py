"""Memory-bounded thematic retrieval for the hosted demonstration."""

from functools import lru_cache

from database.connection import get_connection
from ml.lyrical_model_cache import get_lyrical_model
from ml.lyrical_semantics import (
    LyricalSemanticProcessor,
    MODEL_ID,
    MODEL_REVISION,
)
from ml.thematic_search_loader import build_search_index


CANDIDATE_LIMIT = 1000


@lru_cache(maxsize=1)
def load_processor():
    return LyricalSemanticProcessor(
        get_lyrical_model(
            MODEL_ID,
            revision=MODEL_REVISION,
            local_files_only=True,
        ),
        max_tokens=256,
    )


def search_hosted(query, limit, offset, allowed=None):

    processor = load_processor()

    if (
        processor.token_count(query, prefix="query: ")
        > processor.model.max_seq_length
    ):
        raise ValueError("Query exceeds model token limit")

    vector = processor._encode(["query: " + query])[0]
    vector_literal = str(vector.tolist())

    where = ""
    params = []

    if allowed is not None:
        where = "WHERE recording_id = ANY(%s)"
        params = [list(allowed)]

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM hosted_thematic_song_index"
            )
            searchable = cur.fetchone()[0]

            cur.execute(
                f"""
                SELECT COUNT(*)
                FROM hosted_thematic_song_index
                {where}
                """,
                params,
            )
            eligible = cur.fetchone()[0]

            cur.execute(
                f"""
                WITH candidates AS MATERIALIZED (
                    SELECT recording_id, profile_id
                    FROM hosted_thematic_song_index
                    {where}
                    ORDER BY embedding <=> %s::vector,
                             recording_id
                    LIMIT %s
                )
                SELECT
                    rl.recording_id,
                    rl.lyrics_text,
                    rl.content_sha256,
                    sp.song_embedding,
                    sp.section_embeddings,
                    sp.section_token_counts,
                    sp.section_count
                FROM candidates c
                JOIN lyric_semantic_profiles sp
                    USING (profile_id)
                JOIN recording_lyrics rl
                    USING (lyric_id)
                ORDER BY rl.recording_id
                """,
                params + [vector_literal, CANDIDATE_LIMIT],
            )

            rows = cur.fetchall()

        conn.rollback()

    index, diagnostics = build_search_index(rows)

    if index is None:
        return [], searchable, eligible, 0

    results = index.search_vector(
        vector,
        limit=limit,
        offset=offset,
        song_weight=0.60,
    )

    for result in results:
        result["method"] = "two_stage_semantic_query_retrieval"

    return results, searchable, eligible, len(index.recording_ids)
