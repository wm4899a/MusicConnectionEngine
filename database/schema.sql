CREATE TABLE artists (
    artist_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    musicbrainz_id UUID UNIQUE,
    wikidata_id VARCHAR(20) UNIQUE,
    name VARCHAR(255) NOT NULL,
    artist_type VARCHAR(50),
    country VARCHAR(100),
    region VARCHAR(100),
    begin_date DATE,
    end_date DATE,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE albums (
    album_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    musicbrainz_id UUID UNIQUE,
    title VARCHAR(255) NOT NULL,
    primary_type VARCHAR(50),
    secondary_types TEXT[],
    release_date DATE,
    release_date_raw VARCHAR(20),
    release_date_precision VARCHAR(10),
    country VARCHAR(100),
    city_or_scene VARCHAR(150),
    sonic_description TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE artist_albums (
    artist_id BIGINT NOT NULL,
    album_id BIGINT NOT NULL,
    artist_role VARCHAR(50) DEFAULT 'primary',
    credited_as VARCHAR(255),

    PRIMARY KEY (artist_id, album_id),

    FOREIGN KEY (artist_id)
        REFERENCES artists(artist_id)
        ON DELETE CASCADE,

    FOREIGN KEY (album_id)
        REFERENCES albums(album_id)
        ON DELETE CASCADE
);



CREATE TABLE genres (
    genre_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    musicbrainz_id UUID UNIQUE,
    name VARCHAR(255) NOT NULL UNIQUE,
    parent_genre_id BIGINT,
    description TEXT,

    FOREIGN KEY (parent_genre_id)
        REFERENCES genres(genre_id)
        ON DELETE SET NULL
);


CREATE TABLE album_genres (
    album_id BIGINT NOT NULL,
    genre_id BIGINT NOT NULL,
    vote_count INTEGER NOT NULL DEFAULT 0,

    PRIMARY KEY (album_id, genre_id),

    FOREIGN KEY (album_id)
        REFERENCES albums(album_id)
        ON DELETE CASCADE,

    FOREIGN KEY (genre_id)
        REFERENCES genres(genre_id)
        ON DELETE CASCADE
);

CREATE TABLE artist_source_records (
    source_record_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    artist_id BIGINT NOT NULL,
    source_name VARCHAR(50) NOT NULL,
    external_id VARCHAR(255) NOT NULL,
    raw_data JSONB NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (artist_id)
        REFERENCES artists(artist_id)
        ON DELETE CASCADE
);

CREATE TABLE album_source_records (
    source_record_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    album_id BIGINT NOT NULL,
    source_name VARCHAR(50) NOT NULL,
    external_id VARCHAR(255) NOT NULL,
    raw_data JSONB NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (album_id)
        REFERENCES albums(album_id)
        ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS recording_audio_features (
    recording_id BIGINT PRIMARY KEY
        REFERENCES recordings(recording_id)
        ON DELETE CASCADE,

    bpm DOUBLE PRECISION
        CHECK (bpm BETWEEN 20 AND 400),

    bpm_histogram_first_peak_bpm_mean DOUBLE PRECISION,
    bpm_histogram_second_peak_bpm_mean DOUBLE PRECISION,

    danceability DOUBLE PRECISION,
    onset_rate DOUBLE PRECISION,

    key_key TEXT,
    key_scale TEXT,

    tuning_frequency DOUBLE PRECISION,
    tuning_equal_tempered_deviation DOUBLE PRECISION,

    average_loudness DOUBLE PRECISION,
    dynamic_complexity DOUBLE PRECISION,

    source_name TEXT NOT NULL DEFAULT 'AcousticBrainz',
    source_snapshot DATE NOT NULL DEFAULT DATE '2022-06-23',
    submission_offset INTEGER NOT NULL DEFAULT 0,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE OR REPLACE VIEW album_audio_profiles AS
WITH album_recordings AS (
    SELECT DISTINCT
        ar.album_id,
        rr.recording_id
    FROM album_releases ar
    JOIN release_recordings rr
        ON rr.release_id = ar.release_id
)
SELECT
    ar.album_id,

    COUNT(*) AS total_recordings,
    COUNT(f.recording_id) AS analyzed_recordings,
    COUNT(f.bpm) AS bpm_recordings,

    COUNT(f.bpm)::DOUBLE PRECISION
        / COUNT(*) AS bpm_coverage,

    AVG(f.bpm) AS mean_bpm,

    PERCENTILE_CONT(0.5)
        WITHIN GROUP (ORDER BY f.bpm) AS median_bpm,

    MIN(f.bpm) AS min_bpm,
    MAX(f.bpm) AS max_bpm,
    STDDEV_POP(f.bpm) AS bpm_stddev,

    AVG(f.danceability) AS mean_danceability,
    AVG(f.onset_rate) AS mean_onset_rate,
    AVG(f.average_loudness) AS mean_loudness,
    AVG(f.dynamic_complexity) AS mean_dynamic_complexity,

    AVG(f.tuning_frequency) AS mean_tuning_frequency,

    COUNT(*) FILTER (
        WHERE f.key_scale IN ('major', 'minor')
    ) AS known_scale_recordings,

    CASE
        WHEN COUNT(*) FILTER (
            WHERE f.key_scale IN ('major', 'minor')
        ) >= COUNT(*) * 0.5
        THEN AVG(
            CASE
                WHEN f.key_scale = 'major' THEN 1.0
                WHEN f.key_scale = 'minor' THEN 0.0
            END
        )
    END AS major_scale_fraction

FROM album_recordings ar
LEFT JOIN recording_audio_features f
    ON f.recording_id = ar.recording_id

GROUP BY ar.album_id
HAVING COUNT(f.recording_id) > 0;