from data_pipeline.runners.artist_fact_checkpoint import (
    load_checkpoint,
    save_checkpoint,
)


def test_load_checkpoint_when_missing(tmp_path):
    path = tmp_path / "checkpoint.json"

    checkpoint = load_checkpoint(path)

    assert checkpoint == {
        "last_artist_id": 0,
        "artists_processed": 0,
        "facts_inserted": 0,
    }


def test_save_and_reload_checkpoint(tmp_path):
    path = tmp_path / "checkpoint.json"

    expected = {
        "last_artist_id": 100,
        "artists_processed": 75,
        "facts_inserted": 420,
    }

    save_checkpoint(expected, path)

    assert path.exists()
    assert load_checkpoint(path) == expected


def test_checkpoint_can_be_updated(tmp_path):
    path = tmp_path / "checkpoint.json"

    save_checkpoint({
        "last_artist_id": 50,
        "artists_processed": 40,
        "facts_inserted": 200,
    }, path)

    updated = {
        "last_artist_id": 100,
        "artists_processed": 75,
        "facts_inserted": 420,
    }

    save_checkpoint(updated, path)

    assert load_checkpoint(path) == updated
    assert not path.with_suffix(".tmp").exists()