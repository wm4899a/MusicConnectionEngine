-- Migration 010: Historical entity acquisition tracking

CREATE TABLE IF NOT EXISTS historical_entity_acquisition (
    entity_id BIGINT PRIMARY KEY
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    status VARCHAR(30) NOT NULL DEFAULT 'pending',

    attempt_count INTEGER NOT NULL DEFAULT 0,

    redirected_wikidata_id VARCHAR(32),

    last_error TEXT,

    last_attempt_at TIMESTAMPTZ,

    completed_at TIMESTAMPTZ,

    CONSTRAINT historical_acquisition_valid_status
        CHECK (
            status IN (
                'pending',
                'success',
                'missing',
                'redirected',
                'failed'
            )
        ),

    CONSTRAINT historical_acquisition_valid_attempts
        CHECK (attempt_count >= 0),

    CONSTRAINT historical_acquisition_valid_redirect
        CHECK (
            redirected_wikidata_id IS NULL
            OR redirected_wikidata_id ~ '^Q[1-9][0-9]*$'
        ),

    CONSTRAINT historical_acquisition_redirect_required
        CHECK (
            status <> 'redirected'
            OR redirected_wikidata_id IS NOT NULL
        )
);


CREATE INDEX IF NOT EXISTS idx_historical_acquisition_status
    ON historical_entity_acquisition (status);