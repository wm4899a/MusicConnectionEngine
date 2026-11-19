import json
from pathlib import Path


DEFAULT_CHECKPOINT = Path(
    "data_pipeline/data/artists/artist_fact_checkpoint.json"
)


def load_checkpoint(path=DEFAULT_CHECKPOINT):
    """
    Load progress from a previous enrichment run.
    """
    if not path.exists():
        return {
            "last_artist_id": 0,
            "artists_processed": 0,
            "facts_inserted": 0,
        }

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_checkpoint(checkpoint, path=DEFAULT_CHECKPOINT):
    """
    Save progress safely using an atomic file replacement.
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = path.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(checkpoint, file, indent=2)

    temporary_path.replace(path)