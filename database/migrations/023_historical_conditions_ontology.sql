-- Controlled vocabulary for comparative historical intelligence.

CREATE TABLE IF NOT EXISTS historical_conditions (
    condition_key VARCHAR(100) PRIMARY KEY,
    label VARCHAR(255) NOT NULL,
    definition TEXT NOT NULL,
    ontology_version VARCHAR(20) NOT NULL DEFAULT '1.0',

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT historical_condition_key_format
        CHECK (condition_key ~ '^[a-z][a-z0-9_]*$'),

    CONSTRAINT historical_condition_label_nonempty
        CHECK (LENGTH(TRIM(label)) > 0),

    CONSTRAINT historical_condition_definition_nonempty
        CHECK (LENGTH(TRIM(definition)) > 0)
);


-- Directed relationships between historical conditions.

CREATE TABLE IF NOT EXISTS historical_condition_relationships (
    child_condition_key VARCHAR(100) NOT NULL
        REFERENCES historical_conditions(condition_key)
        ON DELETE CASCADE,

    parent_condition_key VARCHAR(100) NOT NULL
        REFERENCES historical_conditions(condition_key)
        ON DELETE CASCADE,

    relationship_type VARCHAR(50) NOT NULL DEFAULT 'is_a',
    rationale TEXT NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (
        child_condition_key,
        parent_condition_key,
        relationship_type
    ),

    CONSTRAINT condition_relationship_no_self
        CHECK (
            child_condition_key <> parent_condition_key
        ),

    CONSTRAINT condition_relationship_type
        CHECK (relationship_type IN ('is_a')),

    CONSTRAINT condition_relationship_rationale
        CHECK (LENGTH(TRIM(rationale)) > 0)
);


-- Reviewed assignments of conditions to historical contexts.

CREATE TABLE IF NOT EXISTS historical_context_conditions (
    context_entity_id BIGINT NOT NULL,
    context_type VARCHAR(50) NOT NULL,

    condition_key VARCHAR(100) NOT NULL
        REFERENCES historical_conditions(condition_key)
        ON DELETE CASCADE,

    review_status VARCHAR(20) NOT NULL DEFAULT 'pending',

    rationale TEXT NOT NULL,
    source_name VARCHAR(100) NOT NULL,
    source_url TEXT NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (
        context_entity_id,
        context_type,
        condition_key
    ),

    FOREIGN KEY (context_entity_id, context_type)
        REFERENCES historical_context_registry(
            entity_id,
            context_type
        )
        ON DELETE CASCADE,

    CONSTRAINT context_condition_review_status
        CHECK (
            review_status IN (
                'pending',
                'approved',
                'rejected'
            )
        ),

    CONSTRAINT context_condition_rationale
        CHECK (LENGTH(TRIM(rationale)) > 0),

    CONSTRAINT context_condition_source_name
        CHECK (LENGTH(TRIM(source_name)) > 0),

    CONSTRAINT context_condition_source_url
        CHECK (LENGTH(TRIM(source_url)) > 0)
);


CREATE INDEX IF NOT EXISTS idx_condition_relationship_parent
    ON historical_condition_relationships(
        parent_condition_key
    );

CREATE INDEX IF NOT EXISTS idx_context_condition_key
    ON historical_context_conditions(condition_key);

CREATE INDEX IF NOT EXISTS idx_context_condition_review
    ON historical_context_conditions(review_status);
