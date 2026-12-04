CREATE TABLE IF NOT EXISTS instruments (
    instrument_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    musicbrainz_id UUID NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    instrument_type VARCHAR(100),
    description TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT instrument_name_nonempty
        CHECK (LENGTH(TRIM(name)) > 0)
);


CREATE TABLE IF NOT EXISTS instrument_relationships (
    relationship_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    source_instrument_id BIGINT NOT NULL
        REFERENCES instruments(instrument_id)
        ON DELETE CASCADE,

    target_instrument_id BIGINT NOT NULL
        REFERENCES instruments(instrument_id)
        ON DELETE CASCADE,

    relationship_type VARCHAR(50) NOT NULL
        CHECK (relationship_type IN (
            'subtype_of',
            'derived_from',
            'related_to',
            'hybrid_of',
            'part_of'
        )),

    source_name VARCHAR(100) NOT NULL,
    source_url TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT no_self_instrument_relationship
        CHECK (source_instrument_id <> target_instrument_id),

    CONSTRAINT unique_instrument_relationship
        UNIQUE (
            source_instrument_id,
            target_instrument_id,
            relationship_type
        )
);


CREATE INDEX IF NOT EXISTS idx_instruments_name
    ON instruments(LOWER(name));


CREATE INDEX IF NOT EXISTS idx_instruments_type
    ON instruments(instrument_type);


CREATE INDEX IF NOT EXISTS idx_instrument_relationships_source
    ON instrument_relationships(source_instrument_id);


CREATE INDEX IF NOT EXISTS idx_instrument_relationships_target
    ON instrument_relationships(target_instrument_id);