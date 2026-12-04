-- Cache resolved Wikidata entity labels.
-- Shared across artist, genre, and historical enrichment.

CREATE TABLE IF NOT EXISTS wikidata_entity_labels (
    wikidata_id VARCHAR(32) NOT NULL,
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    label TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT wikidata_entity_labels_pkey
        PRIMARY KEY (wikidata_id, language),

    CONSTRAINT wikidata_entity_labels_nonempty
        CHECK (LENGTH(TRIM(label)) > 0)
);