CREATE TABLE IF NOT EXISTS music_credits (
    credit_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    artist_id BIGINT NOT NULL
        REFERENCES artists(artist_id)
        ON DELETE CASCADE,

    release_id BIGINT
        REFERENCES album_releases(release_id)
        ON DELETE CASCADE,

    recording_id BIGINT
        REFERENCES recordings(recording_id)
        ON DELETE CASCADE,

    role VARCHAR(100) NOT NULL,
    relationship_type_id UUID,
    credited_as VARCHAR(255),

    begin_date_raw VARCHAR(20),
    end_date_raw VARCHAR(20),

    attributes JSONB NOT NULL DEFAULT '{}'::jsonb,

    source_name VARCHAR(100) NOT NULL DEFAULT 'MusicBrainz',
    source_url TEXT,

    credit_fingerprint TEXT NOT NULL UNIQUE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT credit_scope_valid
        CHECK (
            (release_id IS NOT NULL AND recording_id IS NULL)
            OR
            (release_id IS NULL AND recording_id IS NOT NULL)
        )
);


CREATE TABLE IF NOT EXISTS music_credit_instruments (
    credit_id BIGINT NOT NULL
        REFERENCES music_credits(credit_id)
        ON DELETE CASCADE,

    instrument_id BIGINT NOT NULL
        REFERENCES instruments(instrument_id)
        ON DELETE CASCADE,

    PRIMARY KEY (credit_id, instrument_id)
);


CREATE TABLE IF NOT EXISTS record_labels (
    label_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    musicbrainz_id UUID NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS release_labels (
    release_id BIGINT NOT NULL
        REFERENCES album_releases(release_id)
        ON DELETE CASCADE,

    label_id BIGINT NOT NULL
        REFERENCES record_labels(label_id)
        ON DELETE CASCADE,

    catalogue_number TEXT NOT NULL DEFAULT '',

    PRIMARY KEY (
        release_id,
        label_id,
        catalogue_number
    )
);


CREATE TABLE IF NOT EXISTS recording_places (
    place_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    musicbrainz_id UUID NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    place_type VARCHAR(100),
    address TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS recording_place_relationships (
    relationship_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    recording_id BIGINT NOT NULL
        REFERENCES recordings(recording_id)
        ON DELETE CASCADE,

    place_id BIGINT NOT NULL
        REFERENCES recording_places(place_id)
        ON DELETE CASCADE,

    relationship_type VARCHAR(100) NOT NULL,

    begin_date_raw VARCHAR(20),
    end_date_raw VARCHAR(20),

    source_name VARCHAR(100) NOT NULL DEFAULT 'MusicBrainz',
    source_url TEXT,

    relationship_fingerprint TEXT NOT NULL UNIQUE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE INDEX IF NOT EXISTS idx_music_credits_artist
    ON music_credits(artist_id);

CREATE INDEX IF NOT EXISTS idx_music_credits_release
    ON music_credits(release_id);

CREATE INDEX IF NOT EXISTS idx_music_credits_recording
    ON music_credits(recording_id);

CREATE INDEX IF NOT EXISTS idx_music_credits_role
    ON music_credits(role);

CREATE INDEX IF NOT EXISTS idx_credit_instruments_instrument
    ON music_credit_instruments(instrument_id);

CREATE INDEX IF NOT EXISTS idx_release_labels_label
    ON release_labels(label_id);

CREATE INDEX IF NOT EXISTS idx_recording_places_recording
    ON recording_place_relationships(recording_id);

CREATE INDEX IF NOT EXISTS idx_recording_places_place
    ON recording_place_relationships(place_id);