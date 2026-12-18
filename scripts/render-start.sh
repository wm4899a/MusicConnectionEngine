#!/usr/bin/env bash
set -euo pipefail

export HF_HOME="$PWD/.hosted-model-cache"
export MCE_THEMATIC_BACKEND=pgvector

exec gunicorn \
    --workers 1 \
    --timeout 180 \
    --bind "0.0.0.0:${PORT:-10000}" \
    app.main:app
