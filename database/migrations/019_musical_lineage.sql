-- MusicBrainz lineage identities are separate from catalog membership.
-- Resolve membership by joining the typed MBID to recordings or musical_works.
CREATE TABLE IF NOT EXISTS musical_lineage_entities (
    entity_type TEXT NOT NULL CHECK (entity_type IN ('recording', 'work')),
    musicbrainz_id UUID NOT NULL,
    source_title TEXT NOT NULL,
    source_snapshot TEXT NOT NULL,
    PRIMARY KEY (entity_type, musicbrainz_id)
);
CREATE TABLE IF NOT EXISTS musical_lineage_relationships (
    source_table TEXT NOT NULL,
    source_relationship_id BIGINT NOT NULL CHECK (source_relationship_id > 0),
    link_id BIGINT NOT NULL CHECK (link_id > 0),
    relationship_type_id UUID NOT NULL,
    relationship_type TEXT NOT NULL CHECK (length(trim(relationship_type)) > 0),
    forward_phrase TEXT NOT NULL,
    reverse_phrase TEXT NOT NULL,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('recording', 'work')),
    entity0_mbid UUID NOT NULL,
    entity1_mbid UUID NOT NULL,
    metadata JSONB NOT NULL,
    PRIMARY KEY (source_table, source_relationship_id),
    CHECK ((source_table = 'l_recording_recording' AND entity_type = 'recording') OR
           (source_table = 'l_work_work' AND entity_type = 'work')),
    FOREIGN KEY (entity_type, entity0_mbid) REFERENCES musical_lineage_entities(entity_type, musicbrainz_id),
    FOREIGN KEY (entity_type, entity1_mbid) REFERENCES musical_lineage_entities(entity_type, musicbrainz_id)
);
CREATE INDEX IF NOT EXISTS idx_lineage_entity0 ON musical_lineage_relationships(entity_type, entity0_mbid);
CREATE INDEX IF NOT EXISTS idx_lineage_entity1 ON musical_lineage_relationships(entity_type, entity1_mbid);
CREATE INDEX IF NOT EXISTS idx_lineage_type ON musical_lineage_relationships(relationship_type);
