-- Music Connection Engine
-- Migration 008: Historical and cultural knowledge graph

-- Canonical Wikidata entities.

CREATE TABLE IF NOT EXISTS historical_entities (
    entity_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    wikidata_id VARCHAR(32) NOT NULL UNIQUE,
    label TEXT,
    description TEXT,
    entity_type VARCHAR(100),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT historical_entity_valid_qid
        CHECK (wikidata_id ~ '^Q[1-9][0-9]*$')
);


-- Explicit artist-to-entity statements.

CREATE TABLE IF NOT EXISTS historical_statements (
    statement_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    artist_id BIGINT NOT NULL
        REFERENCES artists(artist_id)
        ON DELETE CASCADE,

    entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    wikidata_statement_id TEXT NOT NULL UNIQUE,

    property_id VARCHAR(32) NOT NULL,
    property_name VARCHAR(100) NOT NULL,

    statement_rank VARCHAR(20) NOT NULL DEFAULT 'normal',

    qualifiers JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_references JSONB NOT NULL DEFAULT '[]'::jsonb,

    source_name VARCHAR(100) NOT NULL DEFAULT 'Wikidata',
    source_url TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT historical_statement_valid_rank
        CHECK (statement_rank IN ('normal', 'preferred')),

    CONSTRAINT historical_statement_valid_property
        CHECK (property_id ~ '^P[1-9][0-9]*$'),

    CONSTRAINT historical_statement_qualifiers_object
        CHECK (jsonb_typeof(qualifiers) = 'object'),

    CONSTRAINT historical_statement_references_array
        CHECK (jsonb_typeof(source_references) = 'array')
);


-- Explicit relationships between historical entities.

CREATE TABLE IF NOT EXISTS historical_entity_relationships (
    relationship_id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    source_entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    target_entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    wikidata_statement_id TEXT NOT NULL UNIQUE,

    property_id VARCHAR(32) NOT NULL,
    relationship_type VARCHAR(100) NOT NULL,

    statement_rank VARCHAR(20) NOT NULL DEFAULT 'normal',

    qualifiers JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_references JSONB NOT NULL DEFAULT '[]'::jsonb,

    source_name VARCHAR(100) NOT NULL DEFAULT 'Wikidata',
    source_url TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT historical_relationship_no_self_reference
        CHECK (source_entity_id <> target_entity_id),

    CONSTRAINT historical_relationship_valid_rank
        CHECK (statement_rank IN ('normal', 'preferred')),

    CONSTRAINT historical_relationship_valid_property
        CHECK (property_id ~ '^P[1-9][0-9]*$'),

    CONSTRAINT historical_relationship_qualifiers_object
        CHECK (jsonb_typeof(qualifiers) = 'object'),

    CONSTRAINT historical_relationship_references_array
        CHECK (jsonb_typeof(source_references) = 'array')
);


-- Temporal statements about artists or historical entities.

CREATE TABLE IF NOT EXISTS historical_temporal_facts (
    temporal_fact_id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    artist_id BIGINT
        REFERENCES artists(artist_id)
        ON DELETE CASCADE,

    entity_id BIGINT
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    wikidata_statement_id TEXT NOT NULL UNIQUE,

    property_id VARCHAR(32) NOT NULL,
    property_name VARCHAR(100) NOT NULL,

    time_value TEXT NOT NULL,
    time_precision SMALLINT NOT NULL,
    calendar_model TEXT,

    statement_rank VARCHAR(20) NOT NULL DEFAULT 'normal',

    raw_time JSONB NOT NULL,
    qualifiers JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_references JSONB NOT NULL DEFAULT '[]'::jsonb,

    source_name VARCHAR(100) NOT NULL DEFAULT 'Wikidata',
    source_url TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT historical_temporal_single_subject
        CHECK (
            (artist_id IS NOT NULL AND entity_id IS NULL)
            OR
            (artist_id IS NULL AND entity_id IS NOT NULL)
        ),

    CONSTRAINT historical_temporal_valid_precision
        CHECK (time_precision BETWEEN 0 AND 14),

    CONSTRAINT historical_temporal_valid_rank
        CHECK (statement_rank IN ('normal', 'preferred')),

    CONSTRAINT historical_temporal_valid_property
        CHECK (property_id ~ '^P[1-9][0-9]*$'),

    CONSTRAINT historical_temporal_raw_time_object
        CHECK (jsonb_typeof(raw_time) = 'object'),

    CONSTRAINT historical_temporal_qualifiers_object
        CHECK (jsonb_typeof(qualifiers) = 'object'),

    CONSTRAINT historical_temporal_references_array
        CHECK (jsonb_typeof(source_references) = 'array')
);


-- Entity lookup indexes.

CREATE INDEX IF NOT EXISTS idx_historical_entities_label
    ON historical_entities (LOWER(label));

CREATE INDEX IF NOT EXISTS idx_historical_entities_type
    ON historical_entities (entity_type);


-- Artist statement indexes.

CREATE INDEX IF NOT EXISTS idx_historical_statements_artist
    ON historical_statements (artist_id);

CREATE INDEX IF NOT EXISTS idx_historical_statements_entity
    ON historical_statements (entity_id);

CREATE INDEX IF NOT EXISTS idx_historical_statements_property
    ON historical_statements (property_id);

CREATE INDEX IF NOT EXISTS idx_historical_statements_artist_property
    ON historical_statements (artist_id, property_id);


-- Historical graph traversal indexes.

CREATE INDEX IF NOT EXISTS idx_historical_relationships_source
    ON historical_entity_relationships (source_entity_id);

CREATE INDEX IF NOT EXISTS idx_historical_relationships_target
    ON historical_entity_relationships (target_entity_id);

CREATE INDEX IF NOT EXISTS idx_historical_relationships_type
    ON historical_entity_relationships (relationship_type);


-- Temporal lookup indexes.

CREATE INDEX IF NOT EXISTS idx_historical_temporal_artist
    ON historical_temporal_facts (artist_id);

CREATE INDEX IF NOT EXISTS idx_historical_temporal_entity
    ON historical_temporal_facts (entity_id);

CREATE INDEX IF NOT EXISTS idx_historical_temporal_property
    ON historical_temporal_facts (property_id);