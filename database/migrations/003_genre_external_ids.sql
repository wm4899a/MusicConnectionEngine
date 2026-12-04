CREATE TABLE IF NOT EXISTS genre_external_ids (
    id BIGSERIAL PRIMARY KEY,

    genre_id BIGINT NOT NULL
        REFERENCES genres(genre_id)
        ON DELETE CASCADE,

    source VARCHAR(50) NOT NULL,
    external_id VARCHAR(255) NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT unique_genre_external_identity
        UNIQUE (source, external_id),

    CONSTRAINT unique_genre_source
        UNIQUE (genre_id, source)
);

CREATE INDEX IF NOT EXISTS idx_genre_external_ids_genre_id
    ON genre_external_ids(genre_id);