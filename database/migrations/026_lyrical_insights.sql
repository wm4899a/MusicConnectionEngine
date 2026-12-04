-- Separate computational suggestions from reviewed interpretations.

CREATE TABLE lyric_insights (

    insight_id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    profile_id BIGINT NOT NULL
        REFERENCES lyric_semantic_profiles(profile_id)
        ON DELETE CASCADE,

    generator_version TEXT NOT NULL,

    concept_matches JSONB NOT NULL,

    reviewed_summary TEXT,
    reviewed_by TEXT,
    reviewed_at TIMESTAMPTZ,

    generated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT lyric_insights_unique
        UNIQUE (
            profile_id,
            generator_version
        ),

    CONSTRAINT lyric_insights_generator_nonempty
        CHECK (
            LENGTH(TRIM(generator_version)) > 0
        ),

    CONSTRAINT lyric_insights_concepts_array
        CHECK (
            JSONB_TYPEOF(concept_matches) = 'array'
        ),

    CONSTRAINT lyric_insights_review_complete
        CHECK (
            (
                reviewed_summary IS NULL
                AND reviewed_by IS NULL
                AND reviewed_at IS NULL
            )
            OR (
                reviewed_summary IS NOT NULL
                AND LENGTH(TRIM(reviewed_summary)) > 0
                AND reviewed_by IS NOT NULL
                AND LENGTH(TRIM(reviewed_by)) > 0
                AND reviewed_at IS NOT NULL
            )
        )
);

CREATE INDEX lyric_insights_profile_idx
    ON lyric_insights(profile_id);
