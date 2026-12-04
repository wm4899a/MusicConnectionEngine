
"""Resumable ingestion of directly discovered MusicBrainz artists."""

import argparse
import fcntl
import hashlib
import json

from collections import (
    Counter,
    defaultdict,
    deque,
)
from uuid import UUID

from data_pipeline.runners import import_geographic_expansion as geo


FOLDER = geo.ROOT / "balanced_expansion"
CANDIDATES = FOLDER / "artist_candidates.csv"
STATE = FOLDER / "import_checkpoint.json"


def details_match(raw, record):
    """Confirm canonical identity without requiring known geography."""

    expected_country = record.get("country")
    actual_country = raw.get("country")

    return (
        raw.get("id") == record["musicbrainz_id"]
        and geo.norm(raw.get("name") or "")
        == geo.norm(record["original_name"])
        and raw.get("type") != "Character"
        and (
            not expected_country
            or expected_country == actual_country
        )
    )


def main(args):
    # Configure the existing importer for this independent batch.
    geo.FOLDER = FOLDER
    geo.CANDIDATES = CANDIDATES
    geo.STATE = STATE
    geo.details_match = details_match

    _, candidates = geo.read_csv(CANDIDATES)

    fingerprint = hashlib.sha256(
        CANDIDATES.read_bytes()
    ).hexdigest()

    db_ids, _, before = geo.snapshot()

    _, manifest = geo.read_csv(geo.MANIFEST)

    manifest_ids = {
        str(UUID(row["musicbrainz_id"]))
        for row in manifest
        if row.get("musicbrainz_id")
    }

    if STATE.exists():
        state = json.loads(
            STATE.read_text(encoding="utf-8")
        )

        if state["fingerprint"] != fingerprint:
            raise RuntimeError("Candidate file changed.")

        if state["album_limit"] != args.album_limit:
            raise RuntimeError("Album limit changed.")

    else:
        state = {
            "fingerprint": fingerprint,
            "album_limit": args.album_limit,
            "before": before,
            "verification": {},
            "imports": {},
            "credits": {},
        }

        geo.checkpoint(state)

    records = []
    seen = set()

    for row in candidates:
        mid = str(UUID(row["musicbrainz_id"]))

        if mid in seen:
            continue

        seen.add(mid)

        # Allow previously attempted imports to resume.
        if mid not in state["imports"]:
            if mid in db_ids or mid in manifest_ids:
                continue

        record = {
            "original_name": row["original_name"],
            "matched_name": row["original_name"],
            "musicbrainz_id": mid,
            "country": row.get("country", ""),
            "priority": row["discovery_category"],
            "preferred_album_mbid": (
                row["evidence_mbid"]
                if row["evidence_type"] == "release-group"
                else None
            ),
            "score": "",
            "status": "pending_confirmation",
            "reason": (
                "Direct MusicBrainz discovery: "
                + row["discovery_category"]
                + " / "
                + row["discovery_target"]
                + " / evidence "
                + row["evidence_mbid"]
            ),
        }

        records.append(record)

    pending = [
        record for record in records
        if state["imports"].get(
            record["musicbrainz_id"], {}
        ).get("status") != "complete"
    ]

    # Balance discovery categories throughout ingestion.
    groups = defaultdict(deque)

    for record in pending:
        groups[record["priority"]].append(record)

    pending = []

    while any(groups.values()):
        for group in groups.values():
            if group:
                pending.append(group.popleft())

    if args.limit is not None:
        pending = pending[:args.limit]

    print("BALANCED EXPANSION IMPORT")
    print("=" * 75)
    print(f"Candidate records: {len(candidates):,}")
    print(f"Eligible records: {len(records):,}")
    print(f"Selected pending imports: {len(pending):,}")
    print(f"Albums per artist: {args.album_limit}")

    if args.dry_run:
        print("\nDRY RUN: No artist or album imports.")
        return

    failures = 0

    for index, record in enumerate(pending, 1):
        mid = record["musicbrainz_id"]

        print(
            f"\n[{index:,}/{len(pending):,}] "
            f"{record['original_name']}",
            flush=True,
        )

        try:
            geo.import_one(
                record,
                state,
                args.album_limit,
            )

            record["status"] = "approved"
            state["verification"][mid] = record

            geo.checkpoint(state)
            if index % 100 == 0:
                geo.append_manifest([
                    r for r in state["verification"].values()
                    if r["status"] == "approved"
                ])

            failures = 0

        except Exception as exc:
            failures += 1

            print(f"Import error: {exc}", flush=True)

            if failures >= 3:
                geo.export(state)

                raise RuntimeError(
                    "Three consecutive import failures. "
                    "Checkpoint saved; rerun to resume."
                ) from exc

        finally:
            geo.export(state)

    # Recover manifest additions if a previous run stopped
    # after completing an import but before updating the manifest.
    completed_records = [
        record for record in records
        if state["imports"].get(
            record["musicbrainz_id"], {}
        ).get("status") == "complete"
    ]

    geo.append_manifest(completed_records)

    _, _, after = geo.snapshot()

    (FOLDER / "database_coverage.json").write_text(
        json.dumps(
            {
                "before": state["before"],
                "after": after,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nIMPORT SUMMARY")
    print("=" * 75)

    statuses = Counter(
        item["status"]
        for item in state["imports"].values()
    )

    for status, count in statuses.items():
        print(f"{status}: {count:,}")

    print(
        "Artists added:",
        after["artists"] - state["before"]["artists"],
    )

    print(
        "Albums added:",
        after["albums"] - state["before"]["albums"],
    )

    print("Checkpoint:", STATE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--album-limit",
        type=int,
        default=3,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    args = parser.parse_args()

    if args.album_limit < 1:
        parser.error("--album-limit must be positive")

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    FOLDER.mkdir(parents=True, exist_ok=True)

    with (FOLDER / ".balanced.lock").open("a") as lock:
        fcntl.flock(
            lock,
            fcntl.LOCK_EX | fcntl.LOCK_NB,
        )

        main(args)
