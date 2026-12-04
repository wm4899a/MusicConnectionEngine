"""Generate persistent lyrical concept suggestions."""

import argparse
import hashlib
import json

from database.connection import get_connection

from ml.lyrical_semantics import (
    MODEL_ID,
    MODEL_REVISION,
)

from ml.lyrical_insights import (
    CONCEPTS,
    GENERATOR_VERSION,
    rank_concepts,
)


def generate_insights(profile_id, *, apply=False):

    with get_connection() as conn:

        try:
            with conn.cursor() as cur:

                if not apply:
                    cur.execute("SET TRANSACTION READ ONLY")

                lock = "FOR UPDATE OF l, p" if apply else ""

                cur.execute(f"""
                    SELECT
                        p.song_embedding,
                        p.section_embeddings,
                        p.model_name,
                        p.model_revision,
                        p.content_sha256,
                        l.lyrics_text,
                        l.content_sha256,
                        r.title
                    FROM lyric_semantic_profiles p
                    JOIN recording_lyrics l
                        ON l.lyric_id = p.lyric_id
                    JOIN recordings r
                        ON r.recording_id = l.recording_id
                    WHERE p.profile_id = %s
                      AND l.identity_status = 'approved'
                      AND l.rights_status = 'verified'
                      AND l.analysis_permitted
                      AND l.lyrics_text IS NOT NULL
                    {lock}
                """, (profile_id,))

                row = cur.fetchone()

                if row is None:
                    raise ValueError(
                        "No authorized semantic profile found"
                    )

                (
                    song,
                    sections,
                    model_name,
                    model_revision,
                    profile_hash,
                    text,
                    lyrics_hash,
                    title,
                ) = row

                actual_hash = hashlib.sha256(
                    text.encode("utf-8")
                ).hexdigest()

                if not (
                    actual_hash == lyrics_hash == profile_hash
                ):
                    raise ValueError("Stale semantic profile")

                if (
                    model_name != MODEL_ID
                    or model_revision != MODEL_REVISION
                ):
                    raise ValueError("Incompatible semantic model")

                cur.execute("""
                    SELECT insight_id, concept_matches
                    FROM lyric_insights
                    WHERE profile_id = %s
                      AND generator_version = %s
                """, (
                    profile_id,
                    GENERATOR_VERSION,
                ))

                existing = cur.fetchone()

                if existing is not None:

                    insight_id, matches = existing
                    status = "already_generated"

                else:

                    from sentence_transformers import (
                        SentenceTransformer,
                    )

                    model = SentenceTransformer(
                        MODEL_ID,
                        revision=MODEL_REVISION,
                        device="cpu",
                        local_files_only=True,
                    )

                    concept_ids = list(CONCEPTS)

                    queries = model.encode(
                        [
                            "query: " + CONCEPTS[key]
                            for key in concept_ids
                        ],
                        normalize_embeddings=True,
                        convert_to_numpy=True,
                        show_progress_bar=False,
                    )

                    matches = rank_concepts(
                        song,
                        sections,
                        queries,
                        concept_ids,
                    )

                    for match in matches:
                        match["description"] = CONCEPTS[
                            match["concept_id"]
                        ]

                    insight_id = None
                    status = "ready_to_insert"

                    if apply:

                        cur.execute("""
                            INSERT INTO lyric_insights (
                                profile_id,
                                generator_version,
                                concept_matches
                            )
                            VALUES (%s, %s, %s::jsonb)
                            RETURNING insight_id
                        """, (
                            profile_id,
                            GENERATOR_VERSION,
                            json.dumps(
                                matches,
                                allow_nan=False,
                            ),
                        ))

                        insight_id = cur.fetchone()[0]
                        status = "inserted"

            if apply:
                conn.commit()
            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    return {
        "profile_id": profile_id,
        "insight_id": insight_id,
        "title": title,
        "matches": matches,
        "status": status,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("profile_id", type=int)
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    result = generate_insights(
        args.profile_id,
        apply=args.apply,
    )

    print("\nLYRICAL INSIGHT GENERATION")
    print("=" * 75)

    print("Mode:", "APPLY" if args.apply else "DRY RUN")
    print("Song:", result["title"])
    print("Profile ID:", result["profile_id"])
    print("Insight ID:", result["insight_id"])
    print("Concepts evaluated:", len(result["matches"]))

    print("\nTOP CONCEPT SUGGESTIONS")
    print("=" * 75)

    for match in result["matches"][:8]:

        print(f"\n{match['description']}")

        print(
            "  Song similarity:",
            f"{match['song_similarity']:.6f}",
        )

        print(
            "  Section similarity:",
            f"{match['section_similarity']:.6f}",
        )

        print(
            "  Supporting section:",
            match["section_index"] + 1,
        )

    print("\nStatus:", result["status"])
    print("INTERPRETATIONS AUTOMATICALLY APPROVED: 0")


if __name__ == "__main__":
    main()
