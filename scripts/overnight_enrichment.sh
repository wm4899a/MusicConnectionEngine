#!/usr/bin/env bash

set -u
set -o pipefail

cd "$(dirname "$0")/.."

PYTHON="$PWD/.venv/bin/python"
INTERVAL=3600

mkdir -p logs

LOCK="logs/.overnight_enrichment.lock"

if ! mkdir "$LOCK" 2>/dev/null; then
    echo "Another enrichment workflow may be running."
    exit 1
fi

trap 'rmdir "$LOCK"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

run_stage() {
    local name="$1"
    shift

    echo
    echo "=============================================="
    echo "$(date) | START: $name"
    echo "=============================================="

    "$@"
    local result=$?

    echo "$(date) | END: $name | Exit: $result"

    if [ "$result" -ne 0 ]; then
        echo "WARNING: Review errors from $name"
    fi

    return "$result"
}

run_cycle() {
    local failed=0

    run_stage "Complete discographies" \
        "$PYTHON" -u -m \
        data_pipeline.runners.import_bulk_discographies \
        --apply || failed=1

    run_stage "Album and track metadata" \
        "$PYTHON" -u -m \
        data_pipeline.album_metadata.import_bulk_metadata \
        --apply || failed=1

    run_stage "Musical credits" \
        "$PYTHON" -u -m \
        data_pipeline.album_metadata.import_bulk_credits \
        --apply || failed=1

    run_stage "Artist descriptions" \
        "$PYTHON" -u -c \
        'from data_pipeline.artists.artist_descriptions import import_artist_descriptions; print(import_artist_descriptions(limit=100000, dry_run=False))' \
        || failed=1

    return "$failed"
}

while true; do
    echo
    echo "$(date) | STARTING ENRICHMENT CYCLE"

    if run_cycle; then
        echo "$(date) | CYCLE COMPLETE"
    else
        echo "$(date) | CYCLE COMPLETE WITH WARNINGS"
    fi

    if ! pgrep -f \
        '[p]ython.*-m data_pipeline.runners.import_balanced_expansion' \
        >/dev/null; then

        echo "Artist ingestion no longer running."
        echo "Executing final enrichment cycle."

        run_cycle
        exit $?
    fi

    echo "$(date) | Next cycle in 60 minutes."
    sleep "$INTERVAL"
done
