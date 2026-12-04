
from data_pipeline.runners.import_local_artist_facts import (
    import_local_artist_facts,
)
from data_pipeline.runners.artist_fact_checkpoint import (
    load_checkpoint,
    save_checkpoint,
)


def run_artist_fact_batch(
    limit=50,
    after_artist_id=0,
    dry_run=True,
):
    """
    Process one batch of artists.

    Reject incomplete batches so the checkpoint
    cannot advance past unresolved facts.
    """
    result = import_local_artist_facts(
        limit=limit,
        after_artist_id=after_artist_id,
        dry_run=dry_run,
    )

    if result["facts_unresolved"] > 0:
        raise RuntimeError(
            f"Batch incomplete: "
            f"{result['facts_unresolved']} unresolved facts."
        )

    return result


def run_checkpointed_batch(limit=50, dry_run=True):
    """
    Run one batch and save progress only after success.
    """
    checkpoint = load_checkpoint()

    result = run_artist_fact_batch(
        limit=limit,
        after_artist_id=checkpoint["last_artist_id"],
        dry_run=dry_run,
    )

    # Never advance the checkpoint during a dry run
    # or when no artists remain.
    if dry_run or result["artists_processed"] == 0:
        return result

    updated_checkpoint = {
        "last_artist_id": result["last_artist_id"],
        "artists_processed": (
            checkpoint["artists_processed"]
            + result["artists_processed"]
        ),
        "facts_inserted": (
            checkpoint["facts_inserted"]
            + result["facts_inserted"]
        ),
    }

    save_checkpoint(updated_checkpoint)

    return result


def run_artist_fact_import(
    batch_size=50,
    max_batches=None,
    dry_run=True,
):
    """
    Process artist facts in successive checkpointed batches.

    max_batches allows us to limit a run for testing.
    """
    batches_completed = 0
    total_artists = 0
    total_inserted = 0

    while max_batches is None or batches_completed < max_batches:
        result = run_checkpointed_batch(
            limit=batch_size,
            dry_run=dry_run,
        )

        if result["artists_processed"] == 0:
            print("\nNo remaining artists. Import complete.")
            break

        batches_completed += 1
        total_artists += result["artists_processed"]
        total_inserted += result["facts_inserted"]

        print(
            f"\nBatch {batches_completed} complete | "
            f"Artists: {total_artists} | "
            f"New facts: {total_inserted} | "
            f"Last artist ID: {result['last_artist_id']}"
        )

        # A dry run does not advance checkpoints.
        # Stop after one batch to avoid repeating it.
        if dry_run:
            break

    return {
        "batches_completed": batches_completed,
        "artists_processed": total_artists,
        "facts_inserted": total_inserted,
    }
