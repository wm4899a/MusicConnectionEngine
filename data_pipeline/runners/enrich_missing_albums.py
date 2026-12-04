import argparse
import json
from pathlib import Path

from database.connection import get_connection
from data_pipeline.albums.import_albums import import_album_batch
from data_pipeline.runners.artist_fact_checkpoint import (
    load_checkpoint,
    save_checkpoint,
)


CHECKPOINT_PATH = Path(
    "data_pipeline/data/albums/album_enrichment_checkpoint.json"
)

WORKLIST_PATH = Path(
    "data_pipeline/data/albums/album_enrichment_worklist.json"
)

def get_next_artist(after_artist_id):
    """Retrieve the next artist from the fixed enrichment worklist."""
    with WORKLIST_PATH.open("r", encoding="utf-8") as file:
        artists = json.load(file)

    for artist in artists:
        if artist["artist_id"] > after_artist_id:
            return (
                artist["artist_id"],
                artist["name"],
                artist["musicbrainz_id"],
            )

    return None


def run(max_artists=None, albums_per_artist=5, apply=False):
    """Process artists sequentially and checkpoint successful imports."""
    checkpoint = load_checkpoint(CHECKPOINT_PATH)
    processed = 0

    while max_artists is None or processed < max_artists:
        artist = get_next_artist(checkpoint["last_artist_id"])

        if artist is None:
            print("No remaining eligible artists.")
            break

        artist_id, name, musicbrainz_id = artist

        if not apply:
            print(
                f"PREVIEW: {artist_id} | {name} | "
                f"{musicbrainz_id}"
            )
            processed += 1
            checkpoint["last_artist_id"] = artist_id
            continue

        print(f"Processing: {artist_id} | {name}", flush=True)

        try:
            imported = import_album_batch(
                artist_musicbrainz_id=str(musicbrainz_id),
                limit=albums_per_artist,
                new_only=True,
            )
        except Exception:
            print(
                f"FAILED: {name} ({artist_id}). "
                "Checkpoint unchanged for this artist.",
                flush=True,
            )
            raise

        checkpoint["last_artist_id"] = artist_id
        checkpoint["artists_processed"] += 1
        checkpoint["facts_inserted"] += imported

        save_checkpoint(checkpoint, CHECKPOINT_PATH)

        processed += 1

        print(
            f"COMPLETED: {name} | "
            f"Albums imported: {imported}",
            flush=True,
        )

    print(f"Artists processed this run: {processed}")


def main():
    parser = argparse.ArgumentParser(
        description="Checkpointed MusicBrainz album enrichment."
    )
    parser.add_argument("--max-artists", type=int)
    parser.add_argument(
        "--albums-per-artist",
        type=int,
        default=None,
        help="Maximum albums per artist (default: all qualifying albums)",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.apply and args.albums_per_artist is not None:
        parser.error(
            "Checkpointed imports require complete discographies. "
            "Omit --albums-per-artist when using --apply."
        )
    if (
            (args.max_artists is not None and args.max_artists < 1)
            or (
            args.albums_per_artist is not None
            and args.albums_per_artist < 1
    )
    ):
        parser.error("Batch sizes must be positive.")

    run(
        max_artists=args.max_artists,
        albums_per_artist=args.albums_per_artist,
        apply=args.apply,
    )


if __name__ == "__main__":
    main()