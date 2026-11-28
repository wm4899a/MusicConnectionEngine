from unittest.mock import patch

import pytest

from data_pipeline.album_metadata.import_cached_metadata import (
    load_manifest,
    import_batch,
    main,
)

MODULE = "data_pipeline.album_metadata.import_cached_metadata"


@pytest.fixture
def payloads():
    return [
        (
            1,
            {"id": "release-1", "title": "Album One"},
            {"sample": {"album_id": "1"}},
        ),
        (
            2,
            {"id": "release-2", "title": "Album Two"},
            {"sample": {"album_id": "2"}},
        ),
    ]


@pytest.fixture
def import_result():
    return {
        "recordings": 5,
        "tracks": 5,
        "personnel": 3,
        "credits": 10,
        "instrument_associations": 4,
        "label_associations": 1,
        "place_relationships": 2,
        "source_inserted": True,
    }


def test_load_manifest(tmp_path):
    path = tmp_path / "manifest.csv"

    path.write_text(
        "album_id,title\n1,Album One\n2,Album Two\n"
    )

    result = load_manifest(path)

    assert set(result) == {1, 2}
    assert result[1]["title"] == "Album One"


def test_duplicate_manifest_ids_rejected(tmp_path):
    path = tmp_path / "manifest.csv"

    path.write_text(
        "album_id,title\n1,Album One\n1,Album Two\n"
    )

    with pytest.raises(ValueError, match="Duplicate"):
        load_manifest(path)


def test_batch_success(payloads, import_result, tmp_path):
    with patch(
        f"{MODULE}.load_payloads",
        return_value=payloads,
    ):
        with patch(
            f"{MODULE}.enrich_album",
            return_value=import_result,
        ):
            result = import_batch(tmp_path)

    assert result["totals"]["succeeded"] == 2
    assert result["totals"]["credits"] == 20
    assert result["totals"]["recordings"] == 10
    assert result["totals"]["new_source_records"] == 2
    assert result["failures"] == []


def test_batch_defaults_to_dry_run(
    payloads, import_result, tmp_path
):
    with patch(
        f"{MODULE}.load_payloads",
        return_value=payloads,
    ):
        with patch(
            f"{MODULE}.enrich_album",
            return_value=import_result,
        ) as enrich:
            result = import_batch(tmp_path)

    assert result["dry_run"] is True

    for call in enrich.call_args_list:
        assert call.kwargs["dry_run"] is True


def test_batch_permanent_mode(
    payloads, import_result, tmp_path
):
    with patch(
        f"{MODULE}.load_payloads",
        return_value=payloads,
    ):
        with patch(
            f"{MODULE}.enrich_album",
            return_value=import_result,
        ) as enrich:
            result = import_batch(
                tmp_path,
                dry_run=False,
            )

    assert result["dry_run"] is False

    for call in enrich.call_args_list:
        assert call.kwargs["dry_run"] is False


def test_batch_limit(payloads, import_result, tmp_path):
    with patch(
        f"{MODULE}.load_payloads",
        return_value=payloads,
    ):
        with patch(
            f"{MODULE}.enrich_album",
            return_value=import_result,
        ) as enrich:
            result = import_batch(tmp_path, limit=1)

    assert result["totals"]["succeeded"] == 1
    assert enrich.call_count == 1


@pytest.mark.parametrize("limit", [0, -1])
def test_invalid_limit(tmp_path, limit):
    with pytest.raises(ValueError):
        import_batch(tmp_path, limit=limit)


def test_batch_continues_after_failure(
    payloads, import_result, tmp_path
):
    with patch(
        f"{MODULE}.load_payloads",
        return_value=payloads,
    ):
        with patch(
            f"{MODULE}.enrich_album",
            side_effect=[
                RuntimeError("Import failed"),
                import_result,
            ],
        ):
            result = import_batch(tmp_path)

    assert result["totals"]["failed"] == 1
    assert result["totals"]["succeeded"] == 1
    assert result["failures"][0]["album_id"] == 1


def test_existing_source_not_counted(
    payloads, import_result, tmp_path
):
    import_result["source_inserted"] = False

    with patch(
        f"{MODULE}.load_payloads",
        return_value=payloads,
    ):
        with patch(
            f"{MODULE}.enrich_album",
            return_value=import_result,
        ):
            result = import_batch(tmp_path)

    assert result["totals"]["new_source_records"] == 0


def test_empty_batch(tmp_path):
    with patch(
        f"{MODULE}.load_payloads",
        return_value=[],
    ):
        with patch(f"{MODULE}.enrich_album") as enrich:
            result = import_batch(tmp_path)

    enrich.assert_not_called()
    assert result["failures"] == []


def test_cli_default_dry_run():
    with patch("sys.argv", ["import_cached_metadata"]):
        with patch(
            f"{MODULE}.import_batch",
            return_value={"failures": []},
        ) as batch:
            assert main() == 0

    assert batch.call_args.kwargs["dry_run"] is True


def test_cli_apply_mode():
    with patch(
        "sys.argv",
        ["import_cached_metadata", "--apply"],
    ):
        with patch(
            f"{MODULE}.import_batch",
            return_value={"failures": []},
        ) as batch:
            assert main() == 0

    assert batch.call_args.kwargs["dry_run"] is False


def test_cli_failure_exit_code():
    with patch("sys.argv", ["import_cached_metadata"]):
        with patch(
            f"{MODULE}.import_batch",
            return_value={
                "failures": [{"album_id": 1}],
            },
        ):
            assert main() == 1