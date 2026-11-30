CREATE TABLE IF NOT EXISTS historical_context_scopes (
    scope_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    context_entity_id BIGINT NOT NULL,

    context_type VARCHAR(50) NOT NULL,

    geographical_entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    scope_type VARCHAR(50) NOT NULL,

    start_year INTEGER,
    end_year INTEGER,

    review_status VARCHAR(20) NOT NULL DEFAULT 'pending',

    rationale TEXT NOT NULL,
    source_name VARCHAR(100) NOT NULL,
    source_url TEXT NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT context_scope_registry_fk
        FOREIGN KEY (context_entity_id, context_type)
        REFERENCES historical_context_registry (
            entity_id,
            context_type
        )
        ON DELETE CASCADE,

    CONSTRAINT context_scope_no_self
        CHECK (
            context_entity_id <> geographical_entity_id
        ),

    CONSTRAINT context_scope_type
        CHECK (
            scope_type IN (
                'event_location',
                'affected_region',
                'cultural_center',
                'migration_origin',
                'migration_destination'
            )
        ),

    CONSTRAINT context_scope_review_status
        CHECK (
            review_status IN (
                'pending',
                'approved',
                'rejected'
            )
        ),

    CONSTRAINT context_scope_start_year
        CHECK (
            start_year IS NULL OR start_year > 0
        ),

    CONSTRAINT context_scope_end_year
        CHECK (
            end_year IS NULL OR end_year > 0
        ),

    CONSTRAINT context_scope_year_order
        CHECK (
            start_year IS NULL
            OR end_year IS NULL
            OR start_year <= end_year
        ),

    CONSTRAINT context_scope_rationale
        CHECK (LENGTH(TRIM(rationale)) > 0),

    CONSTRAINT context_scope_source_name
        CHECK (LENGTH(TRIM(source_name)) > 0),

    CONSTRAINT context_scope_source_url
        CHECK (LENGTH(TRIM(source_url)) > 0)
);


CREATE UNIQUE INDEX IF NOT EXISTS
    uq_historical_context_scope

ON historical_context_scopes (
    context_entity_id,
    context_type,
    geographical_entity_id,
    scope_type,
    COALESCE(start_year, 0),
    COALESCE(end_year, 0)
);


CREATE INDEX IF NOT EXISTS
    idx_context_scope_context

ON historical_context_scopes (
    context_entity_id,
    context_type
);


CREATE INDEX IF NOT EXISTS
    idx_context_scope_geography

ON historical_context_scopes (
    geographical_entity_id
);


CREATE INDEX IF NOT EXISTS
    idx_context_scope_review

ON historical_context_scopes (
    review_status
);