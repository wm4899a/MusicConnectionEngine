-- Recording-specific lyrical text and source provenance.
-- Multiple sources and lyrical versions may exist for a recording.

CREATE TABLE recording_lyrics (

    lyric_id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    recording_id BIGINT NOT NULL
        REFERENCES recordings(recording_id)
        ON DELETE CASCADE,

    -- External source identity and version.
    source_name TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    source_version TEXT NOT NULL,
    source_url TEXT NOT NULL,

    -- Original lyrical content.
    lyrics_text TEXT,
    language_code TEXT,
    content_sha256 VARCHAR(64),

    -- Identity verification.
    identity_status TEXT NOT NULL
        DEFAULT 'candidate',

    identity_evidence JSONB NOT NULL
        DEFAULT '{}'::jsonb,

    -- Permissions are evaluated independently.
    rights_status TEXT NOT NULL
        DEFAULT 'unverified',

    rights_basis TEXT,

    storage_permitted BOOLEAN NOT NULL
        DEFAULT FALSE,

    analysis_permitted BOOLEAN NOT NULL
        DEFAULT FALSE,

    display_permitted BOOLEAN NOT NULL
        DEFAULT FALSE,

    rights_reviewed_at TIMESTAMPTZ,

    retrieved_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT recording_lyrics_source_unique
        UNIQUE (
            recording_id,
            source_name,
            source_record_id,
            source_version
        ),

    CONSTRAINT recording_lyrics_source_nonempty
        CHECK (
            LENGTH(TRIM(source_name)) > 0
            AND LENGTH(TRIM(source_record_id)) > 0
            AND LENGTH(TRIM(source_version)) > 0
            AND LENGTH(TRIM(source_url)) > 0
        ),

    CONSTRAINT recording_lyrics_identity_status_valid
        CHECK (
            identity_status IN (
                'candidate',
                'approved',
                'rejected'
            )
        ),

    CONSTRAINT recording_lyrics_identity_evidence_object
        CHECK (
            JSONB_TYPEOF(identity_evidence) = 'object'
        ),

    CONSTRAINT recording_lyrics_rights_status_valid
        CHECK (
            rights_status IN (
                'unverified',
                'verified',
                'denied'
            )
        ),

    CONSTRAINT recording_lyrics_permissions_verified
        CHECK (
            NOT (
                storage_permitted
                OR analysis_permitted
                OR display_permitted
            )
            OR (
                rights_status = 'verified'
                AND rights_basis IS NOT NULL
                AND LENGTH(TRIM(rights_basis)) > 0
                AND rights_reviewed_at IS NOT NULL
            )
        ),

    CONSTRAINT recording_lyrics_text_authorized
        CHECK (
            lyrics_text IS NULL
            OR (
                storage_permitted
                AND identity_status = 'approved'
                AND LENGTH(TRIM(lyrics_text)) > 0
                AND content_sha256 IS NOT NULL
                AND retrieved_at IS NOT NULL
            )
        ),

    CONSTRAINT recording_lyrics_hash_valid
        CHECK (
            content_sha256 IS NULL
            OR content_sha256 ~ '^[0-9a-f]{64}$'
        )
);

CREATE INDEX recording_lyrics_recording_idx
    ON recording_lyrics(recording_id);

CREATE INDEX recording_lyrics_source_idx
    ON recording_lyrics(
        source_name,
        source_record_id
    );

CREATE INDEX recording_lyrics_display_idx
    ON recording_lyrics(recording_id)
    WHERE display_permitted
      AND identity_status = 'approved'
      AND lyrics_text IS NOT NULL;

CREATE INDEX recording_lyrics_analysis_idx
    ON recording_lyrics(recording_id)
    WHERE analysis_permitted
      AND identity_status = 'approved'
      AND lyrics_text IS NOT NULL;
