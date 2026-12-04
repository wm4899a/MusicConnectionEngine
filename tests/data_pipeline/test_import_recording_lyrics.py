import hashlib
import json

import pytest

from data_pipeline.runners.import_recording_lyrics import (
    prepare_lyrics,
)


@pytest.fixture
def fixture(tmp_path):

    text = "Original test verse.\n\nAnother original verse."

    (tmp_path / "lyrics.txt").write_bytes(
        text.encode("utf-8")
    )

    manifest = {
        "recording_id": 123,
        "source_name": "synthetic_test",
        "source_record_id": "test_song",
        "source_version": "1",
        "source_url": "https://example.invalid/test",
        "language_code": "en",
        "text_file": "lyrics.txt",
        "content_sha256": hashlib.sha256(
            text.encode("utf-8")
        ).hexdigest(),
        "identity_status": "approved",
        "identity_evidence": {
            "verification_method": "synthetic fixture",
            "reviewed_by": "test",
        },
        "rights_status": "verified",
        "rights_basis": "Original synthetic fixture",
        "rights_reviewed_at": "2026-12-04T00:00:00Z",
        "retrieved_at": "2026-12-04T00:00:00Z",
        "permissions": {
            "storage": True,
            "analysis": True,
            "display": False,
        },
    }

    path = tmp_path / "manifest.json"

    return path, manifest, text


def prepare(fixture):

    path, manifest, text = fixture

    path.write_text(json.dumps(manifest))

    return prepare_lyrics(path)


def test_preserve_original_text(fixture):

    result = prepare(fixture)

    assert result["lyrics_text"] == fixture[2]
    assert result["recording_id"] == 123
    assert result["storage_permitted"] is True
    assert result["analysis_permitted"] is True
    assert result["display_permitted"] is False


@pytest.mark.parametrize("field,value", [
    ("recording_id", 0),
    ("recording_id", True),
    ("identity_status", "candidate"),
    ("identity_evidence", {}),
    ("rights_status", "unverified"),
    ("rights_basis", ""),
    ("source_name", ""),
    ("content_sha256", "invalid"),
    ("rights_reviewed_at", "2026-12-04T00:00:00"),
])
def test_invalid_manifest(fixture, field, value):

    fixture[1][field] = value

    with pytest.raises(ValueError):
        prepare(fixture)


def test_storage_permission_required(fixture):

    fixture[1]["permissions"]["storage"] = False

    with pytest.raises(ValueError):
        prepare(fixture)


def test_permissions_require_boolean(fixture):

    fixture[1]["permissions"]["display"] = "yes"

    with pytest.raises(ValueError):
        prepare(fixture)


def test_modified_lyrics_rejected(fixture):

    path, manifest, text = fixture

    (path.parent / "lyrics.txt").write_text(
        "Modified text"
    )

    with pytest.raises(ValueError):
        prepare(fixture)


def test_display_independent_of_analysis(fixture):

    fixture[1]["permissions"]["display"] = True
    fixture[1]["permissions"]["analysis"] = False

    record = prepare(fixture)

    assert record["display_permitted"] is True
    assert record["analysis_permitted"] is False
