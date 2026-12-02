-- Preserve original source titles without artificial length limits.
ALTER TABLE album_releases
    ALTER COLUMN title TYPE TEXT;

ALTER TABLE recordings
    ALTER COLUMN title TYPE TEXT;

ALTER TABLE release_recordings
    ALTER COLUMN track_title TYPE TEXT;

-- Support zero-position tracks, including hidden introductions.
-- Negative track positions remain invalid.
ALTER TABLE release_recordings
    DROP CONSTRAINT IF EXISTS track_position_positive,
    DROP CONSTRAINT IF EXISTS track_position_nonnegative,
    ADD CONSTRAINT track_position_nonnegative
        CHECK (track_position >= 0);
