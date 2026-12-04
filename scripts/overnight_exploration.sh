#!/usr/bin/env bash
# One sequential, restartable enrichment queue. Launch from any working directory.
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="$PWD/.venv/bin/python"
mode="${1:---check}"
[[ "$mode" == --check || "$mode" == --run ]] || { echo 'Usage: --check|--run'; exit 2; }
mkdir -p logs backups
lock=logs/.overnight_enrichment.lock
mkdir "$lock" 2>/dev/null || { echo "Another workflow holds $lock; investigate before removing"; exit 1; }
trap 'rmdir "$lock"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
stamp=$(date +%Y%m%d_%H%M%S)
exec > >(tee "logs/exploration_overnight_${stamp}.log") 2>&1
if pgrep -f '[p]ython.*data_pipeline\.(runners\.import_|album_metadata\.import_|runners\.enrich_exploration|historical\.acquire_metadata)' >/dev/null; then
    echo 'Another importer appears active. Stop and inspect it before running this queue.'
    exit 1
fi
[[ -x "$PYTHON" ]]
root="$HOME/MusicBrainzBulk"
[[ "$(tr -d '[:space:]' < "$root/SCHEMA_SEQUENCE")" == 31 ]]
for table in area area_type iso_3166_1 artist artist_alias artist_alias_type l_area_area link link_type; do
    [[ -s "$root/mbdump/$table" ]] || { echo "Missing $table"; exit 1; }
done
for module in data_pipeline.album_metadata.import_bulk_credits data_pipeline.runners.import_bulk_relationships data_pipeline.runners.backfill_credit_instruments; do
    help=$("$PYTHON" -m "$module" --help)
    [[ "$help" == *--apply* ]] || { echo "Missing --apply: $module"; exit 1; }
done
"$PYTHON" -m pytest tests -q
if [[ "$mode" == --check ]]; then
    echo 'Preflight passed. No database changes or external requests.'
    exit 0
fi
backup="backups/pre_exploration_${stamp}.dump"
pg_dump -Fc -d music_connection_engine -f "$backup"
pg_restore -l "$backup" > "$backup.toc"
echo "Backup archive readable (not restore tested): $backup"
psql -X -v ON_ERROR_STOP=1 -d music_connection_engine -f database/migrations/018_exploration_enrichment.sql
stage() {
    echo "$(date) | START $*"
    local rc=0
    "$@" || rc=$?
    echo "$(date) | END ($rc) $*"
    return "$rc"
}
# Prioritize new usable profile data and geography, then refresh relationships.
stage "$PYTHON" -u -m data_pipeline.runners.enrich_exploration local --apply
stage "$PYTHON" -u -c 'from data_pipeline.artists.artist_descriptions import import_artist_descriptions; import_artist_descriptions(limit=100000, dry_run=False)'
# Network failures are fatal for that stage but do not block unrelated local stages.
failed=0
stage "$PYTHON" -u -m data_pipeline.runners.enrich_exploration genre --apply || failed=1
stage "$PYTHON" -u -m data_pipeline.runners.enrich_exploration artist --apply || failed=1
stage "$PYTHON" -u -m data_pipeline.album_metadata.import_bulk_credits --apply
stage "$PYTHON" -u -m data_pipeline.runners.import_bulk_relationships --apply
stage "$PYTHON" -u -m data_pipeline.runners.backfill_credit_instruments --apply
stage "$PYTHON" -u -m data_pipeline.historical.acquire_metadata || failed=1
psql -X -v ON_ERROR_STOP=1 -d music_connection_engine -P pager=off <<'SQL'
SELECT 'areas' AS metric, COUNT(*) FROM musicbrainz_areas UNION ALL
SELECT 'area relationships', COUNT(*) FROM musicbrainz_area_parents UNION ALL
SELECT 'artist sort names', COUNT(*) FROM artist_catalog_metadata UNION ALL
SELECT 'artists with area associations', COUNT(DISTINCT artist_id) FROM artist_area_associations UNION ALL
SELECT 'artist aliases', COUNT(*) FROM artist_catalog_aliases UNION ALL
SELECT 'genre descriptions', COUNT(*) FROM genres WHERE NULLIF(TRIM(description),'') IS NOT NULL UNION ALL
SELECT 'credits', COUNT(*) FROM music_credits UNION ALL
SELECT 'artist relationships', COUNT(*) FROM artist_relationships;
SELECT entity_kind,status,COUNT(*) FROM entity_article_enrichment GROUP BY 1,2 ORDER BY 1,2;
SQL
"$PYTHON" -m pytest tests -q
exit "$failed"
