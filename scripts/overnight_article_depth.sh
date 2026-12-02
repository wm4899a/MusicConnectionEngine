#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="$PWD/.venv/bin/python"
mkdir -p logs backups
lock=logs/.overnight_enrichment.lock
mkdir "$lock" 2>/dev/null || { echo "Another enrichment workflow may be running: $lock"; exit 1; }
trap 'rmdir "$lock"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if pgrep -f '[p]ython.*data_pipeline\.(runners\.(import_|enrich_exploration|expand_article_descriptions)|album_metadata\.import_|historical\.acquire_metadata)' >/dev/null; then
    echo 'Another importer appears active; investigate before continuing.'
    exit 1
fi
stamp=$(date +%Y%m%d_%H%M%S)
exec > >(tee "logs/article_depth_${stamp}.log") 2>&1
"$PYTHON" -m pytest tests/data_pipeline/test_article_depth.py -q
"$PYTHON" -m data_pipeline.runners.expand_article_descriptions
backup="backups/pre_article_depth_${stamp}.dump"
pg_dump -Fc -d music_connection_engine -f "$backup"
pg_restore -l "$backup" > "$backup.toc"
echo "Backup archive readable (not restore-tested): $backup"
"$PYTHON" -u -m data_pipeline.runners.expand_article_descriptions --apply
psql -X -v ON_ERROR_STOP=1 -d music_connection_engine -P pager=off <<'SQL'
SELECT entity_kind, COUNT(*) AS usable_articles,
       ROUND(AVG(LENGTH(article_extract))) AS avg_characters,
       MAX(LENGTH(article_extract)) AS max_characters
FROM entity_article_enrichment
WHERE status='complete' AND NULLIF(TRIM(article_extract),'') IS NOT NULL
GROUP BY entity_kind ORDER BY entity_kind;
SQL
"$PYTHON" -m pytest tests -q
echo 'ARTICLE DEPTH RUN COMPLETE'
