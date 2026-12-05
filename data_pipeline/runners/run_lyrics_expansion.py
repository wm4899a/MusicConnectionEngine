"""Resumable, sequential lyrical acquisition and processing."""

import argparse
import fcntl
import json
import subprocess
import sys
import time

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path


PREFIX = "ACQUISITION_RESULT_JSON:"
BATCH_SIZE = 1000
MAX_RETRIES = 6


def retry_delay(attempt, retry_after=None):
    delay = min(60 * 2 ** (attempt - 1), 900)

    if retry_after:
        try:
            requested = float(retry_after)
        except (TypeError, ValueError):
            try:
                requested = (
                    parsedate_to_datetime(retry_after)
                    - datetime.now(timezone.utc)
                ).total_seconds()
            except (TypeError, ValueError, OverflowError):
                requested = 0

        delay = max(delay, requested)

    return delay


def acquire(review, checkpoint):
    command = [
        sys.executable, "-u", "-m",
        "data_pipeline.runners.acquire_lrclib_lyrics",
        "--limit", str(BATCH_SIZE),
        "--apply",
        "--review", str(review),
        "--checkpoint", str(checkpoint),
    ]

    result = None

    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    ) as process:

        for line in process.stdout:
            print(line, end="", flush=True)

            if line.startswith(PREFIX):
                result = json.loads(
                    line[len(PREFIX):].strip()
                )

        code = process.wait()

    if result is None:
        raise RuntimeError(
            "Acquisition exited without a valid summary"
        )

    return code, result


def process_lyrics():
    subprocess.run([
        sys.executable, "-u", "-m",
        "data_pipeline.runners.process_lyrics_corpus",
        "--limit", str(BATCH_SIZE),
        "--apply",
    ], check=True)


def run(review, checkpoint):
    batch = 0
    retries = 0
    total_inserted = 0
    total_deferred = 0

    while True:
        batch += 1

        print(f"\n{'=' * 75}")
        print(f"ACQUISITION BATCH {batch:,}")
        print(datetime.now(timezone.utc).isoformat())
        print("=" * 75, flush=True)

        code, result = acquire(review, checkpoint)

        counts = result["counts"]
        inserted = counts.get("inserted", 0)

        deferred = sum(
            counts.get(key, 0)
            for key in (
                "validation_failed",
                "http_404",
                "http_410",
            )
        )

        total_inserted += inserted
        total_deferred += deferred

        print("\nSESSION PROGRESS")
        print(f"Lyrics acquired: {total_inserted:,}")
        print(f"Candidates deferred: {total_deferred:,}",
              flush=True)

        if inserted:
            process_lyrics()

        if code == 75:
            retries += 1

            if retries >= MAX_RETRIES:
                raise RuntimeError(
                    "Repeated temporary failures; "
                    "restart after investigating"
                )

            delay = retry_delay(
                retries, result.get("retry_after")
            )

            print(f"Backing off for {delay:.0f} seconds",
                  flush=True)

            time.sleep(delay)
            continue

        if code != 0:
            raise RuntimeError(
                f"Acquisition failed with exit code {code}"
            )

        retries = 0

        if result["selected"] == 0:
            print("Acquisition worklist exhausted")
            break

        if inserted + deferred == 0:
            raise RuntimeError(
                "Batch made no progress; stopping safely"
            )

        time.sleep(30)

    from data_pipeline.runners.process_lyrics_corpus import (
        load_pending,
    )

    while load_pending(1):
        process_lyrics()

    print("\nLYRICAL EXPANSION COMPLETE")
    print(f"New lyrics: {total_inserted:,}")
    print(f"Deferred candidates: {total_deferred:,}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    args = parser.parse_args()

    from data_pipeline.runners.acquire_lrclib_lyrics import (
        load_review,
    )

    load_review(args.review)

    args.checkpoint.parent.mkdir(
        parents=True, exist_ok=True
    )

    lock_path = args.checkpoint.with_suffix(".lock")

    with lock_path.open("a") as lock:
        try:
            fcntl.flock(
                lock, fcntl.LOCK_EX | fcntl.LOCK_NB
            )
        except BlockingIOError:
            parser.error("Acquisition controller already running")

        run(args.review, args.checkpoint)


if __name__ == "__main__":
    main()
