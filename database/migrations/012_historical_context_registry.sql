-- Selectively register entities for historical contextualization.
-- Automated ontology categories alone do not establish eligibility.

CREATE TABLE IF NOT EXISTS historical_context_registry (
    entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    context_type VARCHAR(50) NOT NULL,

    review_status VARCHAR(20) NOT NULL
        DEFAULT 'pending',

    rationale TEXT NOT NULL,

    source_name VARCHAR(100),

    source_url TEXT,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (entity_id, context_type),

    CONSTRAINT historical_context_type_valid
        CHECK (
            context_type IN (
                'historical_event',
                'historical_period',
                'social_movement',
                'political_movement',
                'cultural_movement',
                'migration',
                'musical_event',
                'musical_movement',
                'historical_process'
            )
        ),

    CONSTRAINT historical_context_review_status_valid
        CHECK (
            review_status IN (
                'pending',
                'approved',
                'rejected'
            )
        ),

    CONSTRAINT historical_context_rationale_nonempty
        CHECK (
            LENGTH(TRIM(rationale)) > 0
        ),

    CONSTRAINT historical_context_approval_source
        CHECK (
            review_status <> 'approved'
            OR (
                source_name IS NOT NULL
                AND LENGTH(TRIM(source_name)) > 0
                AND source_url IS NOT NULL
                AND LENGTH(TRIM(source_url)) > 0
            )
        )
);

CREATE INDEX IF NOT EXISTS
    idx_historical_context_type
ON historical_context_registry(context_type);

CREATE INDEX IF NOT EXISTS
    idx_historical_context_review_status
ON historical_context_registry(review_status);