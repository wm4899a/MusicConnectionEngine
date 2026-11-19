from unittest.mock import patch

import pytest

from data_pipeline.runners.import_artist_facts_batch import (
    run_artist_fact_batch,
    run_checkpointed_batch,
    run_artist_fact_import,
)


def test_completed_batch_succeeds():
    result = {
        "artists_processed": 5,
        "facts_available": 53,
        "facts_unresolved": 0,
        "facts_inserted": 36,
        "last_artist_id": 9,
    }

    with patch(
        "data_pipeline.runners.import_artist_facts_batch.import_local_artist_facts",
        return_value=result,
    ) as mock_import:
        actual = run_artist_fact_batch(
            limit=5,
            after_artist_id=0,
            dry_run=False,
        )

    assert actual == result
    mock_import.assert_called_once_with(
        limit=5,
        after_artist_id=0,
        dry_run=False,
    )


def test_incomplete_batch_raises_error():
    result = {
        "artists_processed": 5,
        "facts_available": 51,
        "facts_unresolved": 33,
        "facts_inserted": 0,
        "last_artist_id": 16,
    }

    with patch(
        "data_pipeline.runners.import_artist_facts_batch.import_local_artist_facts",
        return_value=result,
    ):
        with pytest.raises(RuntimeError, match="33 unresolved facts"):
            run_artist_fact_batch(
                limit=5,
                after_artist_id=9,
                dry_run=False,
            )


def test_checkpoint_advances_after_success():
    checkpoint = {
        "last_artist_id": 9,
        "artists_processed": 5,
        "facts_inserted": 36,
    }

    result = {
        "artists_processed": 5,
        "facts_available": 84,
        "facts_unresolved": 0,
        "facts_inserted": 70,
        "last_artist_id": 16,
    }

    with (
        patch(
            "data_pipeline.runners.import_artist_facts_batch.load_checkpoint",
            return_value=checkpoint,
        ),
        patch(
            "data_pipeline.runners.import_artist_facts_batch.run_artist_fact_batch",
            return_value=result,
        ) as mock_run,
        patch(
            "data_pipeline.runners.import_artist_facts_batch.save_checkpoint",
        ) as mock_save,
    ):
        actual = run_checkpointed_batch(limit=5, dry_run=False)

    assert actual == result
    mock_run.assert_called_once_with(
        limit=5,
        after_artist_id=9,
        dry_run=False,
    )
    mock_save.assert_called_once_with({
        "last_artist_id": 16,
        "artists_processed": 10,
        "facts_inserted": 106,
    })


def test_checkpoint_does_not_advance_during_dry_run():
    checkpoint = {
        "last_artist_id": 9,
        "artists_processed": 5,
        "facts_inserted": 36,
    }

    result = {
        "artists_processed": 5,
        "facts_available": 51,
        "facts_unresolved": 0,
        "facts_inserted": 0,
        "last_artist_id": 16,
    }

    with (
        patch(
            "data_pipeline.runners.import_artist_facts_batch.load_checkpoint",
            return_value=checkpoint,
        ),
        patch(
            "data_pipeline.runners.import_artist_facts_batch.run_artist_fact_batch",
            return_value=result,
        ),
        patch(
            "data_pipeline.runners.import_artist_facts_batch.save_checkpoint",
        ) as mock_save,
    ):
        run_checkpointed_batch(limit=5, dry_run=True)

    mock_save.assert_not_called()


def test_checkpoint_does_not_advance_after_failure():
    checkpoint = {
        "last_artist_id": 9,
        "artists_processed": 5,
        "facts_inserted": 36,
    }

    with (
        patch(
            "data_pipeline.runners.import_artist_facts_batch.load_checkpoint",
            return_value=checkpoint,
        ),
        patch(
            "data_pipeline.runners.import_artist_facts_batch.run_artist_fact_batch",
            side_effect=RuntimeError("Batch incomplete"),
        ),
        patch(
            "data_pipeline.runners.import_artist_facts_batch.save_checkpoint",
        ) as mock_save,
    ):
        with pytest.raises(RuntimeError, match="Batch incomplete"):
            run_checkpointed_batch(limit=5, dry_run=False)

    mock_save.assert_not_called()


def test_import_loop_processes_multiple_batches():
    results = [
        {
            "artists_processed": 5,
            "facts_inserted": 20,
            "last_artist_id": 9,
        },
        {
            "artists_processed": 5,
            "facts_inserted": 15,
            "last_artist_id": 16,
        },
        {
            "artists_processed": 0,
            "facts_inserted": 0,
            "last_artist_id": 16,
        },
    ]

    with patch(
        "data_pipeline.runners.import_artist_facts_batch.run_checkpointed_batch",
        side_effect=results,
    ) as mock_run:
        summary = run_artist_fact_import(
            batch_size=5,
            dry_run=False,
        )

    assert summary == {
        "batches_completed": 2,
        "artists_processed": 10,
        "facts_inserted": 35,
    }
    assert mock_run.call_count == 3


def test_import_loop_respects_max_batches():
    result = {
        "artists_processed": 5,
        "facts_inserted": 12,
        "last_artist_id": 9,
    }

    with patch(
        "data_pipeline.runners.import_artist_facts_batch.run_checkpointed_batch",
        return_value=result,
    ) as mock_run:
        summary = run_artist_fact_import(
            batch_size=5,
            max_batches=2,
            dry_run=False,
        )

    assert summary["batches_completed"] == 2
    assert summary["artists_processed"] == 10
    assert summary["facts_inserted"] == 24
    assert mock_run.call_count == 2


def test_import_loop_stops_after_dry_run():
    result = {
        "artists_processed": 5,
        "facts_inserted": 0,
        "last_artist_id": 16,
    }

    with patch(
        "data_pipeline.runners.import_artist_facts_batch.run_checkpointed_batch",
        return_value=result,
    ) as mock_run:
        summary = run_artist_fact_import(
            batch_size=5,
            dry_run=True,
        )

    assert summary["batches_completed"] == 1
    assert summary["artists_processed"] == 5
    mock_run.assert_called_once_with(limit=5, dry_run=True)


def test_import_loop_stops_on_failure():
    successful_batch = {
        "artists_processed": 5,
        "facts_inserted": 12,
        "last_artist_id": 16,
    }

    with patch(
        "data_pipeline.runners.import_artist_facts_batch.run_checkpointed_batch",
        side_effect=[
            successful_batch,
            RuntimeError("Batch incomplete: 3 unresolved facts."),
        ],
    ) as mock_run:
        with pytest.raises(RuntimeError, match="3 unresolved facts"):
            run_artist_fact_import(
                batch_size=5,
                dry_run=False,
            )

    assert mock_run.call_count == 2
