#!/usr/bin/env bash
# Local noncommercial academic use. Derived tag data: CC BY-NC-SA 3.0.
set -euo pipefail
resume=()
if [[ $# -eq 1 && $1 == --credits-only ]]; then
    resume=(--credits-only)
elif [[ $# -ne 0 ]]; then
    echo 'Usage: overnight_catalog_recovery.sh [--credits-only]' >&2
    exit 2
fi
cd "$(dirname "$0")/.."
python="$PWD/.venv/bin/python"
mkdir -p logs backups
lock=logs/.overnight_enrichment.lock
mkdir "$lock" || { echo 'Another workflow holds the lock; inspect before removing it.'; exit 1; }
trap 'rmdir "$lock"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
stamp=$(date +%Y%m%d_%H%M%S)
log="logs/catalog_recovery_${stamp}.log"
exec > >(tee "$log") 2>&1
if pgrep -f '[p]ython.*data_pipeline\.(runners\.|album_metadata\.import_|historical\.acquire_metadata)' >/dev/null; then
    echo 'Another importer is active; stopping.'; exit 1
fi
"$python" -m data_pipeline.runners.recover_catalog_evidence --check
"$python" -m pytest tests -q
backup="backups/pre_catalog_recovery_${stamp}.dump"
pg_dump -Fc -d music_connection_engine -f "$backup"
pg_restore -l "$backup" > "$backup.toc"
"$python" -u -m data_pipeline.runners.recover_catalog_evidence --apply ${resume[@]+"${resume[@]}"} --out "logs/catalog_recovery_${stamp}"
psql -X -v ON_ERROR_STOP=1 -d music_connection_engine -P pager=off <<'SQL'
SELECT COUNT(DISTINCT album_id) AS albums_with_genres FROM album_genres;
SELECT COUNT(*) AS primary_recording_credits FROM music_credits WHERE role='primary recording artist';
SELECT COUNT(*) AS tag_provenance_rows FROM album_genre_bulk_evidence;
SQL
"$python" -m pytest tests -q
printf '\nOVERNIGHT CATALOG RECOVERY COMPLETE\n'
