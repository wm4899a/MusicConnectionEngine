"""Shared process-local transformer cache for lyrical analysis."""

from functools import lru_cache


@lru_cache(maxsize=1)
def _load_model(model_name, revision, device, local_files_only):

    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        model_name,
        revision=revision,
        device=device,
        local_files_only=local_files_only,
    )


def get_lyrical_model(
    model_name_or_path,
    *,
    revision,
    device="cpu",
    local_files_only=True,
):
    """Reuse a model with the same configuration."""

    return _load_model(
        model_name_or_path,
        revision,
        device,
        local_files_only,
    )
