"""Import reviewed, authorized recording-specific lyrical text."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from database.connection import get_connection


def prepare_lyrics(manifest_path):

    manifest_path = Path(manifest_path)
    data = json.loads(manifest_path.read_text())

    required_text = (
        "source_name",
        "source_record_id",
        "source_version",
        "source_url",
        "language_code",
        "rights_basis",
    )

    for key in required_text:

        value = data.get(key)

        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Missing required field: {key}")

    recording_id = data.get("recording_id")

    if type(recording_id) is not int or recording_id <= 0:
        raise ValueError("Invalid recording identity")

    if data.get("identity_status") != "approved":
        raise ValueError("Recording identity requires approval")

    evidence = data.get("identity_evidence")

    if (
        not isinstance(evidence, dict)
        or not evidence.get("verification_method")
        or not evidence.get("reviewed_by")
    ):
        raise ValueError("Missing recording verification evidence")

    if data.get("rights_status") != "verified":
        raise ValueError("Lyrics rights require verification")

    permissions = data.get("permissions")

    if not isinstance(permissions, dict):
        raise ValueError("Missing usage permissions")

    for key in ("storage", "analysis", "display"):

        if type(permissions.get(key)) is not bool:
            raise ValueError(f"Invalid permission: {key}")

    if not permissions["storage"]:
        raise ValueError("Lyrics storage not permitted")

    timestamps = {}

    for key in ("rights_reviewed_at", "retrieved_at"):

        timestamp = datetime.fromisoformat(data[key])

        if timestamp.tzinfo is None:
            raise ValueError(f"Timezone required: {key}")

        timestamps[key] = timestamp

    text_path = manifest_path.parent / data["text_file"]

    raw = text_path.read_bytes()
    text = raw.decode("utf-8")

    if not text.strip() or "\x00" in text:
        raise ValueError("Invalid lyrical text")

    fingerprint = hashlib.sha256(raw).hexdigest()

    if fingerprint != data.get("content_sha256"):
        raise ValueError("Content fingerprint mismatch")

    return {
        "recording_id": recording_id,
        "source_name": data["source_name"],
        "source_record_id": data["source_record_id"],
        "source_version": data["source_version"],
        "source_url": data["source_url"],
        "lyrics_text": text,
        "language_code": data["language_code"],
        "content_sha256": fingerprint,
        "identity_status": "approved",
        "identity_evidence": evidence,
        "rights_status": "verified",
        "rights_basis": data["rights_basis"],
        "storage_permitted": permissions["storage"],
        "analysis_permitted": permissions["analysis"],
        "display_permitted": permissions["display"],
        **timestamps,
    }


def import_lyrics(record, *, apply=False):

    fields = list(record)

    values = [
        json.dumps(record[key])
        if key == "identity_evidence"
        else record[key]
        for key in fields
    ]

    placeholders = [
        "%s::jsonb"
        if key == "identity_evidence"
        else "%s"
        for key in fields
    ]

    with get_connection() as conn:

        try:
            with conn.cursor() as cur:

                if not apply:
                    cur.execute("SET TRANSACTION READ ONLY")

                cur.execute("""
                    SELECT title
                    FROM recordings
                    WHERE recording_id = %s
                """, (record["recording_id"],))

                row = cur.fetchone()

                if row is None:
                    raise ValueError("Recording does not exist")

                title = row[0]

                def find_existing():

                    cur.execute(f"""
                        SELECT {", ".join(fields)}
                        FROM recording_lyrics
                        WHERE recording_id = %s
                          AND source_name = %s
                          AND source_record_id = %s
                          AND source_version = %s
                    """, (
                        record["recording_id"],
                        record["source_name"],
                        record["source_record_id"],
                        record["source_version"],
                    ))

                    existing = cur.fetchone()

                    if existing is None:
                        return False

                    if dict(zip(fields, existing)) != record:
                        raise ValueError(
                            "Existing lyrics identity differs; "
                            "explicit review required"
                        )

                    return True

                if find_existing():
                    status = "already_imported"

                elif not apply:
                    status = "ready_to_import"

                else:

                    cur.execute(f"""
                        INSERT INTO recording_lyrics (
                            {", ".join(fields)}
                        )
                        VALUES (
                            {", ".join(placeholders)}
                        )
                        ON CONFLICT (
                            recording_id,
                            source_name,
                            source_record_id,
                            source_version
                        )
                        DO NOTHING
                        RETURNING lyric_id
                    """, values)

                    inserted = cur.fetchone()

                    if inserted is not None:
                        status = "inserted"

                    elif find_existing():
                        status = "already_imported"

                    else:
                        raise RuntimeError("Unexpected import conflict")

            if apply:
                conn.commit()
            else:
                conn.rollback()

        except Exception:
            conn.rollback()
            raise

    return {
        "recording_id": record["recording_id"],
        "title": title,
        "source": record["source_name"],
        "characters": len(record["lyrics_text"]),
        "fingerprint": record["content_sha256"],
        "analysis_permitted": record["analysis_permitted"],
        "display_permitted": record["display_permitted"],
        "status": status,
    }


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    record = prepare_lyrics(args.manifest)

    result = import_lyrics(record, apply=args.apply)

    print("\nRECORDING LYRICS IMPORT")
    print("=" * 75)
    print("Mode:", "APPLY" if args.apply else "DRY RUN")

    for key, value in result.items():
        print(f"{key:<25} {value}")

    print("EXTERNAL API REQUESTS: 0")


if __name__ == "__main__":
    main()
