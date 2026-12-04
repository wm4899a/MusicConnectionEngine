-- WASABI v2.0 (DOI 10.5281/zenodo.5603369): derived research annotations.
-- Do not treat model outputs as verified lyrical facts or distribute raw source data.
CREATE TABLE IF NOT EXISTS wasabi_song_identities (
    wasabi_song_id TEXT PRIMARY KEY CHECK (wasabi_song_id ~ '^[0-9a-f]{24}$'),
    recording_id BIGINT NOT NULL REFERENCES recordings(recording_id),
    identity_source_members TEXT NOT NULL CHECK (length(identity_source_members)>0),
    source_version TEXT NOT NULL DEFAULT '2.0' CHECK (source_version='2.0')
);
CREATE INDEX IF NOT EXISTS idx_wasabi_song_recording ON wasabi_song_identities(recording_id);
CREATE TABLE IF NOT EXISTS wasabi_topic_definitions (
    topic_id INTEGER PRIMARY KEY CHECK (topic_id>=0),
    terms JSONB NOT NULL CHECK (jsonb_typeof(terms)='array' AND jsonb_array_length(terms)>0),
    source_version TEXT NOT NULL DEFAULT '2.0' CHECK (source_version='2.0')
);
CREATE TABLE IF NOT EXISTS wasabi_song_annotations (
    wasabi_song_id TEXT NOT NULL REFERENCES wasabi_song_identities(wasabi_song_id),
    kind TEXT NOT NULL CHECK (kind IN ('topics','emotion_nlp','emotion_tags','social_tags')),
    source_members TEXT NOT NULL CHECK (length(source_members)>0),
    payload JSONB NOT NULL CHECK (jsonb_typeof(payload)='object' AND payload<>'{}'::jsonb),
    PRIMARY KEY(wasabi_song_id,kind)
);
CREATE INDEX IF NOT EXISTS idx_wasabi_annotation_kind ON wasabi_song_annotations(kind);
