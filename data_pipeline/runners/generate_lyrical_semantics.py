"""Generate persistent semantic profiles for authorized lyrics."""

import argparse
import hashlib

import numpy as np

from database.connection import get_connection
from ml.lyrical_semantics import (
    LyricalSemanticProcessor,
    MODEL_ID,
    MODEL_REVISION,
)


PROCESSOR_VERSION = "1.0"
DIMENSIONS = 384
MAX_TOKENS = 256


def validate_profile(profile):

    song = np.asarray(
        profile["song_embedding"],
        dtype=np.float32,
    )

    sections = np.asarray(
        profile["section_embeddings"],
        dtype=np.float32,
    )

    counts = np.asarray(
        profile["section_token_counts"]
    )

    count = profile["section_count"]

    if count < 1:
        raise ValueError("No lyrical sections")

    if song.shape != (DIMENSIONS,):
        raise ValueError("Invalid song embedding shape")

    if sections.shape != (count, DIMENSIONS):
        raise ValueError("Invalid section embedding shape")

    if (
        counts.shape != (count,)
        or counts.dtype.kind not in "iu"
        or np.any(counts <= 0)
        or np.any(counts > MAX_TOKENS)
    ):
        raise ValueError("Invalid section token counts")

    if (
        not np.isfinite(song).all()
        or not np.isfinite(sections).all()
    ):
        raise ValueError("Nonfinite embeddings")

    if not np.isclose(
        np.linalg.norm(song), 1.0, atol=1e-5
    ):
        raise ValueError("Song embedding not normalized")

    if not np.allclose(
        np.linalg.norm(sections, axis=1),
        1.0,
        atol=1e-5,
    ):
        raise ValueError("Section embeddings not normalized")

    return song.tolist(), sections.tolist(), counts.tolist()


def generate_profile(lyric_id, *, apply=False):

    with get_connection() as conn:

        try:
            with conn.cursor() as cur:

                if not apply:
                    cur.execute("SET TRANSACTION READ ONLY")

                lock = "FOR UPDATE" if apply else ""

                cur.execute(f"""
                    SELECT lyrics_text, content_sha256
                    FROM recording_lyrics
                    WHERE lyric_id = %s
                      AND identity_status = 'approved'
                      AND rights_status = 'verified'
                      AND analysis_permitted
                      AND lyrics_text IS NOT NULL
                    {lock}
                """, (lyric_id,))

                row = cur.fetchone()

                if row is None:
                    raise ValueError(
                        "No authorized lyrical text found"
                    )

                text, fingerprint = row

                if hashlib.sha256(
                    text.encode("utf-8")
                ).hexdigest() != fingerprint:
                    raise ValueError(
                        "Content fingerprint mismatch"
                    )

                identity = (
                    lyric_id,
                    fingerprint,
                    MODEL_ID,
                    MODEL_REVISION,
                    PROCESSOR_VERSION,
                    MAX_TOKENS,
                )

                cur.execute("""
                    SELECT profile_id, section_count
                    FROM lyric_semantic_profiles
                    WHERE lyric_id = %s
                      AND content_sha256 = %s
                      AND model_name = %s
                      AND model_revision = %s
                      AND processor_version = %s
                      AND max_tokens = %s
                """, identity)

                existing = cur.fetchone()

                if existing is not None:

                    result = {
                        "lyric_id": lyric_id,
                        "profile_id": existing[0],
                        "section_count": existing[1],
                        "status": "already_generated",
                    }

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

                    processor = LyricalSemanticProcessor(
                        model,
                        max_tokens=MAX_TOKENS,
                    )

                    profile = processor.analyze(text)

                    song, sections, counts = (
                        validate_profile(profile)
                    )

                    result = {
                        "lyric_id": lyric_id,
                        "section_count": len(sections),
                        "dimensions": DIMENSIONS,
                        "status": "ready_to_insert",
                    }

                    if apply:

                        cur.execute("""
                            INSERT INTO lyric_semantic_profiles (
                                lyric_id,
                                content_sha256,
                                model_name,
                                model_revision,
                                processor_version,
                                max_tokens,
                                embedding_dimensions,
                                section_count,
                                song_embedding,
                                section_embeddings,
                                section_token_counts
                            )
                            VALUES (
                                %s, %s, %s, %s, %s, %s,
                                %s, %s,
                                %s::real[],
                                %s::real[][],
                                %s::integer[]
                            )
                            RETURNING profile_id
                        """, (
                            *identity,
                            DIMENSIONS,
                            len(sections),
                            song,
                            sections,
                            counts,
                        ))

                        result["profile_id"] = (
                            cur.fetchone()[0]
                        )

                        result["status"] = "inserted"

            if apply:
                conn.commit()
            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    return result


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("lyric_id", type=int)
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    result = generate_profile(
        args.lyric_id,
        apply=args.apply,
    )

    print("\nLYRICAL SEMANTIC GENERATION")
    print("=" * 65)

    print("Mode:", "APPLY" if args.apply else "DRY RUN")

    for key, value in result.items():
        print(f"{key:<25} {value}")


if __name__ == "__main__":
    main()
