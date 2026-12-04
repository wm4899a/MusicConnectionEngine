import argparse

from data_pipeline.historical.targeted_acquisition import (
    run_targeted_acquisition,
)
import time
from collections import Counter

from database.connection import get_connection

from data_pipeline.historical.acquisition import (
    load_pending_entities,
    acquire_entity_batch,
)


def run_acquisition(
    batch_size=50,
    max_batches=None,
    delay=1.0,
    retry_failed=False,
):
    """Process historical entity metadata in resumable batches."""

    if not 1 <= batch_size <= 50:
        raise ValueError("Batch size must be between 1 and 50.")

    if delay < 0:
        raise ValueError("Delay cannot be negative.")

    if max_batches is not None and max_batches < 1:
        raise ValueError("Maximum batches must be positive.")

    totals = Counter()
    completed_batches = 0
    consecutive_failures = 0

    start = time.perf_counter()

    print("HISTORICAL METADATA ACQUISITION")
    print("=" * 75)
    print("Batch size:", batch_size)
    print("Delay between batches:", delay)
    print("Retry failed entities:", retry_failed)
    print("Maximum batches:", max_batches)

    with get_connection() as conn:

        while True:

            if (
                max_batches is not None
                and completed_batches >= max_batches
            ):
                break

            try:
                with conn.cursor() as cur:

                    batch = load_pending_entities(
                        cur,
                        limit=batch_size,
                        retry_failed=retry_failed,
                    )

                    if not batch:
                        conn.rollback()
                        break

                    result = acquire_entity_batch(
                        cur,
                        batch,
                    )

                conn.commit()

            except Exception:
                conn.rollback()
                raise

            completed_batches += 1
            totals.update(result)

            elapsed = time.perf_counter() - start

            print(
                f"Batch {completed_batches:>4} | "
                f"Requested: {result['requested']:>3} | "
                f"Success: {result['success']:>3} | "
                f"Missing: {result['missing']:>3} | "
                f"Redirected: {result['redirected']:>3} | "
                f"Failed: {result['failed']:>3} | "
                f"Elapsed: {elapsed:.1f}s",
                flush=True,
            )

            if result["failed"] == result["requested"]:
                consecutive_failures += 1
            else:
                consecutive_failures = 0

            if consecutive_failures >= 3:
                print(
                    "\nStopping after three consecutive "
                    "fully failed batches."
                )
                break

            # Avoid repeatedly selecting the same failed
            # identities during a retry run.
            if retry_failed and result["failed"]:
                print(
                    "\nStopping retry run with unresolved "
                    "failures remaining."
                )
                break

            time.sleep(delay)

        with conn.cursor() as cur:

            cur.execute("""
                SELECT status, COUNT(*)
                FROM historical_entity_acquisition
                GROUP BY status
                ORDER BY status
            """)

            queue = dict(cur.fetchall())

    print("\nSESSION TOTALS")
    print("=" * 75)

    print("Completed batches:", completed_batches)

    for key, value in totals.items():
        print(f"{key:<30} {value:>10,}")

    print("\nDATABASE ACQUISITION QUEUE")
    print("=" * 75)

    for status, count in queue.items():
        print(f"{status:<30} {count:>10,}")

    elapsed = time.perf_counter() - start

    print(f"\nTotal execution time: {elapsed:.3f}s")

    print("\nHISTORICAL METADATA ACQUISITION COMPLETE")

    return dict(totals)


def main():
    parser = argparse.ArgumentParser(
        description="Acquire cached historical entity metadata."
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
    )

    parser.add_argument(
        "--max-batches",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
    )

    parser.add_argument(
        "--retry-failed",
        action="store_true",
    )

    parser.add_argument(
        "--qids",
        nargs="+",
        help="Acquire explicitly selected Wikidata identities",
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit targeted acquisition results",
    )

    args = parser.parse_args()

    if args.qids:
        run_targeted_acquisition(
            args.qids,
            apply=args.apply,
            retry_failed=args.retry_failed,
        )
        return

    if args.apply:
        parser.error("--apply requires --qids")

    run_acquisition(
        batch_size=args.batch_size,
        max_batches=args.max_batches,
        delay=args.delay,
        retry_failed=args.retry_failed,
    )


if __name__ == "__main__":
    main()
