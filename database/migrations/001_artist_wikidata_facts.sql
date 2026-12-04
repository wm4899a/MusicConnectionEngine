
-- Music Connection Engine
-- Migration 001: Wikidata artist enrichment

CREATE TABLE IF NOT EXISTS artist_wikidata_facts (
    fact_id BIGSERIAL PRIMARY KEY,

    artist_id INTEGER NOT NULL
        REFERENCES artists(artist_id)
        ON DELETE CASCADE,

    property_name VARCHAR(100) NOT NULL,

    value_wikidata_id VARCHAR(30) NOT NULL,

    value_label TEXT NOT NULL,

    source VARCHAR(50) NOT NULL DEFAULT 'Wikidata',

    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_artist_wikidata_fact
        UNIQUE (artist_id, property_name, value_wikidata_id)
);

CREATE INDEX IF NOT EXISTS idx_artist_wikidata_facts_artist
    ON artist_wikidata_facts(artist_id);

CREATE INDEX IF NOT EXISTS idx_artist_wikidata_facts_property
    ON artist_wikidata_facts(property_name);

CREATE INDEX IF NOT EXISTS idx_artist_wikidata_facts_value
    ON artist_wikidata_facts(value_wikidata_id);
