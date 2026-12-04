CREATE TABLE IF NOT EXISTS album_releases (
    release_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    album_id BIGINT NOT NULL
        REFERENCES albums(album_id)
        ON DELETE CASCADE,

    musicbrainz_id UUID NOT NULL UNIQUE,
    title VARCHAR(255) NOT NULL,
    release_date_raw VARCHAR(20),
    country VARCHAR(100),
    status VARCHAR(50),
    track_count INTEGER,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT release_track_count_valid
        CHECK (track_count >= 0)
);


CREATE TABLE IF NOT EXISTS recordings (
    recording_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    musicbrainz_id UUID NOT NULL UNIQUE,
    title VARCHAR(255) NOT NULL,
    length_ms INTEGER,
    disambiguation TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT recording_length_valid
        CHECK (length_ms >= 0)
);


CREATE TABLE IF NOT EXISTS release_recordings (
    release_id BIGINT NOT NULL
        REFERENCES album_releases(release_id)
        ON DELETE CASCADE,

    recording_id BIGINT NOT NULL
        REFERENCES recordings(recording_id)
        ON DELETE CASCADE,

    medium_position INTEGER NOT NULL,
    track_position INTEGER NOT NULL,
    track_number VARCHAR(50),
    track_title VARCHAR(255),
    medium_format VARCHAR(100),

    PRIMARY KEY (
        release_id,
        medium_position,
        track_position
    ),

    CONSTRAINT medium_position_positive
        CHECK (medium_position > 0),

    CONSTRAINT track_position_positive
        CHECK (track_position > 0)
);


CREATE TABLE IF NOT EXISTS release_source_records (
    source_record_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    release_id BIGINT NOT NULL
        REFERENCES album_releases(release_id)
        ON DELETE CASCADE,

    source_name VARCHAR(100) NOT NULL,
    external_id VARCHAR(255) NOT NULL,
    raw_data JSONB NOT NULL,

    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE INDEX IF NOT EXISTS idx_album_releases_album
    ON album_releases(album_id);


CREATE INDEX IF NOT EXISTS idx_release_recordings_recording
    ON release_recordings(recording_id);


CREATE INDEX IF NOT EXISTS idx_release_source_records_release
    ON release_source_records(release_id);