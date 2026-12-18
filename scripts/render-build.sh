#!/usr/bin/env bash
set -euo pipefail

python -m pip install \
    --index-url https://download.pytorch.org/whl/cpu \
    "torch==2.15.0"

python -m pip install -r requirements-deploy.txt
python -m pip check

export HF_HOME="$PWD/.hosted-model-cache"

python - <<'PY'
from ml.lyrical_model_cache import get_lyrical_model
from ml.lyrical_semantics import MODEL_ID, MODEL_REVISION

get_lyrical_model(
    MODEL_ID,
    revision=MODEL_REVISION,
    device="cpu",
    local_files_only=False,
)

print("PASS: Semantic model downloaded and verified")
PY
