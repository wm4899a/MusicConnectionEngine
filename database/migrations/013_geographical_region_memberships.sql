CREATE TABLE IF NOT EXISTS geographical_region_memberships (
    membership_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    member_entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    region_entity_id BIGINT NOT NULL
        REFERENCES historical_entities(entity_id)
        ON DELETE CASCADE,

    membership_type VARCHAR(50) NOT NULL,

    start_year INTEGER,
    end_year INTEGER,

    review_status VARCHAR(20) NOT NULL DEFAULT 'pending',

    rationale TEXT NOT NULL,
    source_name VARCHAR(100) NOT NULL,
    source_url TEXT NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT region_membership_no_self
        CHECK (member_entity_id <> region_entity_id),

    CONSTRAINT region_membership_type
        CHECK (
            membership_type IN (
                'cultural_region',
                'historical_region',
                'geographical_region',
                'musical_region'
            )
        ),

    CONSTRAINT region_membership_review_status
        CHECK (
            review_status IN (
                'pending',
                'approved',
                'rejected'
            )
        ),

    CONSTRAINT region_membership_start_year
        CHECK (start_year IS NULL OR start_year > 0),

    CONSTRAINT region_membership_end_year
        CHECK (end_year IS NULL OR end_year > 0),

    CONSTRAINT region_membership_year_order
        CHECK (
            start_year IS NULL
            OR end_year IS NULL
            OR start_year <= end_year
        ),

    CONSTRAINT region_membership_rationale
        CHECK (LENGTH(TRIM(rationale)) > 0),

    CONSTRAINT region_membership_source_name
        CHECK (LENGTH(TRIM(source_name)) > 0),

    CONSTRAINT region_membership_source_url
        CHECK (LENGTH(TRIM(source_url)) > 0)
);


CREATE UNIQUE INDEX IF NOT EXISTS
    uq_geographical_region_membership

ON geographical_region_memberships (
    member_entity_id,
    region_entity_id,
    membership_type,
    COALESCE(start_year, 0),
    COALESCE(end_year, 0)
);


CREATE INDEX IF NOT EXISTS
    idx_region_membership_member

ON geographical_region_memberships (
    member_entity_id
);


CREATE INDEX IF NOT EXISTS
    idx_region_membership_region

ON geographical_region_memberships (
    region_entity_id
);


CREATE INDEX IF NOT EXISTS
    idx_region_membership_review

ON geographical_region_memberships (
    review_status
);