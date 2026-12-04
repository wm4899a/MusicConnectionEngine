-- Versioned semantic representations of authorized lyrical text.

CREATE TABLE lyric_semantic_profiles (

    profile_id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    lyric_id BIGINT NOT NULL
        REFERENCES recording_lyrics(lyric_id)
        ON DELETE CASCADE,

    content_sha256 VARCHAR(64) NOT NULL,

    model_name TEXT NOT NULL,
    model_revision TEXT NOT NULL,
    processor_version TEXT NOT NULL,

    embedding_dimensions INTEGER NOT NULL,
    max_tokens INTEGER NOT NULL,
    section_count INTEGER NOT NULL,

    song_embedding REAL[] NOT NULL,
    section_embeddings REAL[][] NOT NULL,
    section_token_counts INTEGER[] NOT NULL,

    generated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT lyric_semantic_profiles_unique
        UNIQUE (
            lyric_id,
            content_sha256,
            model_name,
            model_revision,
            processor_version,
            max_tokens
        ),

    CONSTRAINT lyric_semantic_hash_valid
        CHECK (
            content_sha256 ~ '^[0-9a-f]{64}$'
        ),

    CONSTRAINT lyric_semantic_configuration_valid
        CHECK (
            embedding_dimensions > 0
            AND max_tokens >= 16
            AND section_count > 0
        ),

    CONSTRAINT lyric_semantic_song_shape
        CHECK (
            array_ndims(song_embedding)
                IS NOT DISTINCT FROM 1
            AND cardinality(song_embedding)
                = embedding_dimensions
        ),

    CONSTRAINT lyric_semantic_section_shape
        CHECK (
            array_ndims(section_embeddings)
                IS NOT DISTINCT FROM 2
            AND array_length(section_embeddings, 1)
                = section_count
            AND array_length(section_embeddings, 2)
                = embedding_dimensions
        ),

    CONSTRAINT lyric_semantic_token_shape
        CHECK (
            array_ndims(section_token_counts)
                IS NOT DISTINCT FROM 1
            AND cardinality(section_token_counts)
                = section_count
            AND 0 < ALL(section_token_counts)
            AND max_tokens >= ALL(section_token_counts)
        )
);

CREATE INDEX lyric_semantic_profiles_lyric_idx
    ON lyric_semantic_profiles(lyric_id);
