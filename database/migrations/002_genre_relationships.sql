CREATE TABLE IF NOT EXISTS genre_relationships (
    relationship_id BIGSERIAL PRIMARY KEY,

    source_genre_id INTEGER NOT NULL
        REFERENCES genres(genre_id) ON DELETE CASCADE,

    target_genre_id INTEGER NOT NULL
        REFERENCES genres(genre_id) ON DELETE CASCADE,

    relationship_type VARCHAR(50) NOT NULL
        CHECK (relationship_type IN (
            'subgenre_of',
            'influenced_by',
            'fusion_of',
            'related_to'
        )),

    source_name VARCHAR(100) NOT NULL,
    source_url TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT no_self_relationship
        CHECK (source_genre_id <> target_genre_id),

    CONSTRAINT unique_genre_relationship
        UNIQUE (
            source_genre_id,
            target_genre_id,
            relationship_type
        )
);

CREATE INDEX IF NOT EXISTS idx_genre_relationships_source
    ON genre_relationships(source_genre_id);

CREATE INDEX IF NOT EXISTS idx_genre_relationships_target
    ON genre_relationships(target_genre_id);