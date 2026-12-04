-- Migration 011: Historical entity category assignments

CREATE TABLE IF NOT EXISTS historical_entity_categories (
    entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    category VARCHAR(100) NOT NULL,

    classification_method VARCHAR(50) NOT NULL
        DEFAULT 'ontology',

    ontology_version VARCHAR(20) NOT NULL
        DEFAULT '1.0',

    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT historical_entity_categories_pkey
        PRIMARY KEY (entity_id, category),

    CONSTRAINT historical_category_nonempty
        CHECK (LENGTH(TRIM(category)) > 0),

    CONSTRAINT historical_category_valid_method
        CHECK (
            classification_method IN (
                'ontology',
                'manual'
            )
        ),

    CONSTRAINT historical_category_version_nonempty
        CHECK (LENGTH(TRIM(ontology_version)) > 0)
);


CREATE INDEX IF NOT EXISTS idx_historical_categories_category
    ON historical_entity_categories (category);