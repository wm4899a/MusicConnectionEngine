#!/usr/bin/env bash
# Local-source enrichment only. Run from repository root inside the existing venv.
set -euo pipefail
ROOT="$HOME/MusicBrainzBulk"
ARCHIVE="$ROOT/20261128-002205-mbdump.tar.bz2"
mode="${1:---prepare}"
[[ "$mode" == --prepare || "$mode" == --run ]] || { echo 'Usage: bash scripts/overnight_enrichment.sh --prepare|--run'; exit 2; }
[[ -f app/main.py && -f "$ROOT/SCHEMA_SEQUENCE" && "$(tr -d '[:space:]' < "$ROOT/SCHEMA_SEQUENCE")" == 31 ]]
mkdir -p logs backups
stamp=$(date +%Y%m%d_%H%M%S)
exec > >(tee "logs/overnight_${stamp}.log") 2>&1
# Extract only missing tables, once, from the same snapshot. No database writes here.
missing=()
for table in area area_type area_alias artist_alias artist_alias_type l_area_area l_area_url l_artist_url l_artist_release_group; do
    [[ -s "$ROOT/mbdump/$table" ]] || missing+=("mbdump/$table")
done
if ((${#missing[@]})); then
    [[ -f "$ARCHIVE" ]]
    tar -xjf "$ARCHIVE" -C "$ROOT" "${missing[@]}"
fi
for table in area area_type area_alias artist_alias artist_alias_type l_area_area l_area_url l_artist_url l_artist_release_group; do
    [[ -s "$ROOT/mbdump/$table" ]]
    ls -lh "$ROOT/mbdump/$table"
done
# Capture the enrichment code so additional jobs can be designed without guessing interfaces.
context="/tmp/mce_overnight_context.txt"
{
    for path in data_pipeline/artists/artist_descriptions.py data_pipeline/genres/enrich_genres.py data_pipeline/runners/import_wikidata_facts.py data_pipeline/clients/wikidata_client.py data_pipeline/historical/acquire_metadata.py data_pipeline/album_metadata/import_bulk_credits.py data_pipeline/runners/import_bulk_relationships.py; do
        printf '\n--- %s ---\n' "$path"
        cat "$path"
    done
    printf '\n--- MusicBrainz source schemas ---\n'
    python - "$ROOT" <<'PY'
import re,sys
from pathlib import Path
schema=(Path(sys.argv[1])/'CreateTables.sql').read_text()
for table in ['artist','artist_alias','artist_alias_type','area','area_type','l_area_area','l_artist_url','l_artist_release_group','link_type','link','iso_3166_1']:
    m=re.search(r'^CREATE TABLE '+table+r' \([^\n]*\n.*?^\);',schema,re.M|re.S)
    print(m.group(0) if m else 'Missing schema: '+table)
PY
    printf '\n--- Downloaded archives ---\n'
    find "$ROOT" -maxdepth 1 -type f -print
    printf '\n--- Credit roles ---\n'
    psql -X -v ON_ERROR_STOP=1 -d music_connection_engine -P pager=off -c 'SELECT role, COUNT(*) FROM music_credits GROUP BY role ORDER BY COUNT(*) DESC;'
} > "$context"
echo "Preparation context: $context"
if [[ "$mode" == --prepare ]]; then
    echo 'Preparation complete. No database changes.'
    exit 0
fi
# Verify installed runner options before launching a writer.
modules=(data_pipeline.album_metadata.import_bulk_credits data_pipeline.runners.import_bulk_relationships data_pipeline.runners.backfill_credit_instruments)
for module in "${modules[@]}"; do
    help=$(python -m "$module" --help)
    [[ "$help" == *--apply* ]] || { echo "Missing --apply in $module"; exit 1; }
done
backup="backups/pre_overnight_${stamp}.dump"
pg_dump -Fc -d music_connection_engine -f "$backup"
pg_restore -l "$backup" > "${backup}.toc"
echo "Backup archive readable: $backup (not restore-tested)"
# Stop on errors; no concurrent database writers. Existing runner transaction policies apply.
for module in "${modules[@]}"; do
    printf '\n--- %s ---\n' "$module"
    python -u -m "$module" --apply
 done
python -m pytest tests -q
psql -X -v ON_ERROR_STOP=1 -d music_connection_engine -P pager=off <<'SQL'
SELECT 'artists' AS entity, COUNT(*) FROM artists UNION ALL
SELECT 'albums', COUNT(*) FROM albums UNION ALL
SELECT 'music_credits', COUNT(*) FROM music_credits UNION ALL
SELECT 'artist_relationships', COUNT(*) FROM artist_relationships UNION ALL
SELECT 'artist_work_relationships', COUNT(*) FROM artist_work_relationships UNION ALL
SELECT 'recording_work_relationships', COUNT(*) FROM recording_work_relationships UNION ALL
SELECT 'music_credit_instruments', COUNT(*) FROM music_credit_instruments;
SQL
