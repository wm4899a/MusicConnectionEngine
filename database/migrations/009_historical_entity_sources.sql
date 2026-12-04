-- Migration 009: Historical entity source records

CREATE TABLE IF NOT EXISTS historical_entity_source_records (
    source_record_id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    source_name VARCHAR(100) NOT NULL,

    external_id VARCHAR(32) NOT NULL,

    raw_data JSONB NOT NULL,

    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT historical_entity_source_unique
        UNIQUE (entity_id, source_name, external_id),

    CONSTRAINT historical_entity_source_valid_data
        CHECK (jsonb_typeof(raw_data) = 'object'),

    CONSTRAINT historical_entity_source_valid_identity
        CHECK (external_id ~ '^Q[1-9][0-9]*$')
);


CREATE INDEX IF NOT EXISTS idx_historical_entity_sources_entity
    ON historical_entity_source_records (entity_id);

CREATE INDEX IF NOT EXISTS idx_historical_entity_sources_external
    ON historical_entity_source_records (external_id);