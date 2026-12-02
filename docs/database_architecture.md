# Database Architecture

## Overview

The Musical Connection Engine uses PostgreSQL as a relational
foundation for an interconnected musical and historical
knowledge graph.

The verified schema contains:

- 54 base tables
- 1 analytical view
- 149 indexes
- 538 database constraints
- 62 foreign key constraints
- 22 numbered migrations

## Major subsystems

| Subsystem | Responsibility |
|---|---|
| Catalog | Artists, albums, editions and recordings |
| Genre ontology | Genre identities, hierarchy and supporting evidence |
| Musical personnel | Credits, collaborators and instrumentation |
| Musical lineage | Works, performances and documented relationships |
| Geography | Areas, geographical hierarchies and artist associations |
| Historical knowledge | Entities, statements, temporal facts and reviewed contexts |
| Sonic analysis | Recording audio features and album-level aggregates |
| Lyrical intelligence | WASABI identities, annotations and topics |
| Provenance | External source records and article references |

## Conceptual entity relationship diagram

The following diagram shows the principal relationships.
It intentionally omits auxiliary tables and some foreign keys.

```mermaid
erDiagram
    ARTISTS ||--o{ ARTIST_ALBUMS : credited_on
    ALBUMS ||--o{ ARTIST_ALBUMS : includes

    ALBUMS ||--o{ ALBUM_RELEASES : editions
    ALBUM_RELEASES ||--o{ RELEASE_RECORDINGS : contains
    RECORDINGS ||--o{ RELEASE_RECORDINGS : appears_on

    ALBUMS ||--o{ ALBUM_GENRES : classified_by
    GENRES ||--o{ ALBUM_GENRES : categorizes
    GENRES ||--o{ GENRE_RELATIONSHIPS : connects

    ARTISTS ||--o{ MUSIC_CREDITS : contributes
    RECORDINGS o|--o{ MUSIC_CREDITS : recording_scope
    ALBUM_RELEASES o|--o{ MUSIC_CREDITS : release_scope

    MUSIC_CREDITS ||--o{ MUSIC_CREDIT_INSTRUMENTS : specifies
    INSTRUMENTS ||--o{ MUSIC_CREDIT_INSTRUMENTS : identifies

    ALBUM_RELEASES ||--o{ RELEASE_LABELS : published_by
    RECORD_LABELS ||--o{ RELEASE_LABELS : publishes

    RECORDINGS ||--o{ RECORDING_WORK_RELATIONSHIPS : realizes
    MUSICAL_WORKS ||--o{ RECORDING_WORK_RELATIONSHIPS : referenced_by

    ARTISTS ||--o{ HISTORICAL_STATEMENTS : associated_with
    HISTORICAL_ENTITIES ||--o{ HISTORICAL_STATEMENTS : referenced_by

    ARTISTS ||--o{ ARTIST_AREA_ASSOCIATIONS : associated_with
    MUSICBRAINZ_AREAS ||--o{ ARTIST_AREA_ASSOCIATIONS : locates

    RECORDINGS ||--o| RECORDING_AUDIO_FEATURES : analyzed_by
    RECORDINGS ||--o{ WASABI_SONG_IDENTITIES : identified_by
    WASABI_SONG_IDENTITIES ||--o{ WASABI_SONG_ANNOTATIONS : annotated_by

    MUSICAL_LINEAGE_ENTITIES ||--o{ MUSICAL_LINEAGE_RELATIONSHIPS : source
    MUSICAL_LINEAGE_ENTITIES ||--o{ MUSICAL_LINEAGE_RELATIONSHIPS : target
```

## Design principles

- Preserve external identifiers independently of internal keys.
- Use normalized association tables for many-to-many relationships.
- Preserve source attribution and source-specific evidence.
- Distinguish documented relationships from computed similarities.
- Preserve uncertainty and incomplete date precision.
- Avoid interpreting geographical or historical proximity as causation.
- Aggregate recording-level audio evidence into album audio profiles.
- Maintain schema changes through numbered SQL migrations.

## Schema authority

The authoritative fresh initialization sequence consists of
database/schema.sql followed by all numbered SQL migrations
in ascending order.

Migration 017 owns the recording audio feature definitions.

Migration 021 supports long source titles and valid
zero-position tracks.

Migration 022 formalizes previously runtime-created catalog
tables and genre description provenance columns.
