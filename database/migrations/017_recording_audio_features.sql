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