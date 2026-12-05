#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON="$PWD/.venv/bin/python"

mkdir -p logs backups

LOCK="logs/.overnight_enrichment.lock"

mkdir "$LOCK" || {
    echo "Another enrichment workflow holds the lock."
    exit 1
}

trap 'rmdir "$LOCK"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

STAMP=$(date +%Y%m%d_%H%M%S)

if pgrep -f '[p]ython.*data_pipeline\.(runners\.|album_metadata\.import_|historical\.acquire_metadata)' >/dev/null; then
    echo "Another importer is active. Stopping."
    exit 1
fi

stage() {
    printf '\n====================================================\n'
    printf '%s | %s\n' "$(date)" "$1"
    printf '====================================================\n'
    shift
    "$@"
}

stage "PREFLIGHT" \
    "$PYTHON" -m data_pipeline.runners.recover_catalog_evidence \
    --check

stage "PRE-ENRICHMENT TESTS" \
    "$PYTHON" -m pytest tests -q

BACKUP="backups/pre_final_enrichment_${STAMP}.dump"

stage "DATABASE BACKUP" \
    pg_dump -Fc -d music_connection_engine -f "$BACKUP"

pg_restore -l "$BACKUP" > "$BACKUP.toc"

echo "Backup archive readable: $BACKUP"

stage "RELEASE AND TRACK METADATA" \
    "$PYTHON" -u -m \
    data_pipeline.album_metadata.import_bulk_metadata \
    --apply

stage "LOCAL GEOGRAPHICAL ENRICHMENT" \
    "$PYTHON" -u -m \
    data_pipeline.runners.enrich_exploration \
    local --apply

stage "COUNTRY RESOLUTION" \
    "$PYTHON" -u -m \
    data_pipeline.runners.resolve_artist_countries \
    --apply

stage "PERSONNEL CREDITS" \
    "$PYTHON" -u -m \
    data_pipeline.album_metadata.import_bulk_credits \
    --apply

stage "MUSICAL RELATIONSHIPS" \
    "$PYTHON" -u -m \
    data_pipeline.runners.import_bulk_relationships \
    --apply

stage "INSTRUMENT ASSOCIATIONS" \
    "$PYTHON" -u -m \
    data_pipeline.runners.backfill_credit_instruments \
    --apply

stage "CATALOG GENRE AND CREDIT RECOVERY" \
    "$PYTHON" -u -m \
    data_pipeline.runners.recover_catalog_evidence \
    --apply --out "logs/final_catalog_recovery_${STAMP}"

stage "AUDIO FEATURE RECOVERY" \
    "$PYTHON" -u -m data_pipeline.runners.recover_audio_features

stage "AUDIO FEATURE IMPORT" \
    "$PYTHON" -u -m data_pipeline.runners.import_recording_audio_features \
    --apply

stage "GENRE ARTICLE ACQUISITION" \
    "$PYTHON" -u -m data_pipeline.runners.enrich_exploration \
    genre --apply

stage "MISSING ARTIST IDENTITIES" \
    "$PYTHON" -u -m scripts.overnight_depth \
    --worker artist

stage "ARTIST ARTICLE ACQUISITION" \
    "$PYTHON" -u -m data_pipeline.runners.enrich_exploration \
    artist --apply

stage "ALBUM DESCRIPTION ACQUISITION" \
    "$PYTHON" -u -m scripts.overnight_depth \
    --worker album

stage "HISTORICAL ARTICLE ACQUISITION" \
    "$PYTHON" -u -m scripts.overnight_depth \
    --worker history

stage "VERIFIED ARTICLE EXPANSION" \
    "$PYTHON" -u -m data_pipeline.runners.expand_article_descriptions \
    --apply

stage "ALBUM LYRICAL ACQUISITION PLANNING" \
    "$PYTHON" -u -m data_pipeline.runners.plan_album_lyrics \
    --target 500 --budget 3000

stage "FINAL TEST SUITE" \
    "$PYTHON" -m pytest tests -q

stage "FINAL DATABASE AUDIT" \
    "$PYTHON" - <<'PY'
from database.connection import get_connection

with get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")

        for table in (
            "artists",
            "albums",
            "artist_albums",
            "genres",
            "album_genres",
            "album_releases",
            "recordings",
            "release_recordings",
            "music_credits",
            "music_credit_instruments",
            "musical_works",
            "artist_relationships",
            "artist_work_relationships",
            "recording_work_relationships",
            "genre_relationships",
            "recording_lyrics",
            "lyric_semantic_profiles",
            "lyric_insights",
        ):
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            print(f"{table:<40} {cur.fetchone()[0]:>15,}")

    conn.rollback()
PY

printf '\nOVERNIGHT FINAL ENRICHMENT COMPLETE\n'
date
