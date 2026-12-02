-- Source-specific geography and descriptions; existing historical facts remain separate.
BEGIN;
CREATE TABLE IF NOT EXISTS musicbrainz_areas (
    area_id BIGINT PRIMARY KEY,
    musicbrainz_id UUID NOT NULL UNIQUE,
    name TEXT NOT NULL,
    area_type TEXT,
    country_code VARCHAR(2),
    ended BOOLEAN NOT NULL,
    source_snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS musicbrainz_area_parents (
    source_relationship_id BIGINT PRIMARY KEY,
    child_area_id BIGINT NOT NULL REFERENCES musicbrainz_areas(area_id),
    parent_area_id BIGINT NOT NULL REFERENCES musicbrainz_areas(area_id),
    begin_date_raw TEXT,
    end_date_raw TEXT,
    ended BOOLEAN NOT NULL,
    source_snapshot TEXT NOT NULL,
    CHECK (child_area_id <> parent_area_id)
);
CREATE INDEX IF NOT EXISTS mb_area_parent_idx ON musicbrainz_area_parents(parent_area_id);
CREATE INDEX IF NOT EXISTS mb_area_child_idx ON musicbrainz_area_parents(child_area_id);
CREATE TABLE IF NOT EXISTS artist_catalog_metadata (
    artist_id BIGINT PRIMARY KEY REFERENCES artists(artist_id) ON DELETE CASCADE,
    sort_name TEXT NOT NULL,
    source_snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS artist_area_associations (
    artist_id BIGINT NOT NULL REFERENCES artists(artist_id) ON DELETE CASCADE,
    area_id BIGINT NOT NULL REFERENCES musicbrainz_areas(area_id),
    association_type TEXT NOT NULL CHECK (association_type IN ('associated_area','begin_area','end_area')),
    source_snapshot TEXT NOT NULL,
    PRIMARY KEY (artist_id, association_type)
);
CREATE INDEX IF NOT EXISTS artist_area_idx ON artist_area_associations(area_id, association_type);
CREATE TABLE IF NOT EXISTS artist_catalog_aliases (
    source_alias_id BIGINT PRIMARY KEY,
    artist_id BIGINT NOT NULL REFERENCES artists(artist_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    sort_name TEXT NOT NULL,
    locale TEXT,
    alias_type TEXT,
    source_snapshot TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS artist_catalog_alias_artist_idx ON artist_catalog_aliases(artist_id);
-- Exact identity joins are checked by the importer before writing.
CREATE TABLE IF NOT EXISTS entity_article_enrichment (
    entity_kind TEXT NOT NULL CHECK (entity_kind IN ('artist','genre')),
    entity_id BIGINT NOT NULL,
    wikidata_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('complete','no_article','unverified')),
    wikidata_description TEXT,
    wikidata_claims JSONB NOT NULL DEFAULT '{}',
    article_title TEXT,
    article_url TEXT,
    article_revision BIGINT,
    article_extract TEXT,
    article_license TEXT,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (entity_kind, entity_id, wikidata_id)
);
COMMIT;
