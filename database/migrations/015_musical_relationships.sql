CREATE TABLE IF NOT EXISTS musical_works (
    work_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    musicbrainz_id UUID NOT NULL UNIQUE,
    title TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artist_relationships (
    relationship_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_artist_id BIGINT NOT NULL REFERENCES artists(artist_id),
    target_artist_id BIGINT NOT NULL REFERENCES artists(artist_id),
    relationship_type TEXT NOT NULL,
    relationship_type_id UUID NOT NULL,
    source_relationship_id BIGINT NOT NULL UNIQUE,
    metadata JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS artist_work_relationships (
    relationship_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    artist_id BIGINT NOT NULL REFERENCES artists(artist_id),
    work_id BIGINT NOT NULL REFERENCES musical_works(work_id),
    relationship_type TEXT NOT NULL,
    relationship_type_id UUID NOT NULL,
    source_relationship_id BIGINT NOT NULL UNIQUE,
    metadata JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS recording_work_relationships (
    relationship_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recording_id BIGINT NOT NULL REFERENCES recordings(recording_id),
    work_id BIGINT NOT NULL REFERENCES musical_works(work_id),
    relationship_type TEXT NOT NULL,
    relationship_type_id UUID NOT NULL,
    source_relationship_id BIGINT NOT NULL UNIQUE,
    metadata JSONB NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_artist_rel_source
    ON artist_relationships(source_artist_id);

CREATE INDEX IF NOT EXISTS idx_artist_rel_target
    ON artist_relationships(target_artist_id);

CREATE INDEX IF NOT EXISTS idx_artist_work_artist
    ON artist_work_relationships(artist_id);

CREATE INDEX IF NOT EXISTS idx_artist_work_work
    ON artist_work_relationships(work_id);

CREATE INDEX IF NOT EXISTS idx_recording_work_recording
    ON recording_work_relationships(recording_id);

CREATE INDEX IF NOT EXISTS idx_recording_work_work
    ON recording_work_relationships(work_id);
