"""Run the complete NSE/BSE daily scanner locally without Streamlit reruns.

Run from the repository root:
    .venv/bin/python scan_all_mac.py
"""
import argparse
import sys
import time

from universe import load_full_universe
from scanner_engine import scan_batch, load_progress


def report(summary, label):
    total = int(summary.get("requested", 0))
    analyzed = int(summary.get("analyzed", 0))
    failed = int(summary.get("failed", 0))
    pending = int(summary.get("pending", 0))
    coverage = analyzed / max(total, 1) * 100
    print(
        f"{label}: analyzed {analyzed:,}/{total:,} ({coverage:.1f}%) | "
        f"failed {failed:,} | unscanned {pending:,}",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Resume and complete the local NSE/BSE cash-equity scan."
    )
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--retry-rounds", type=int, default=2)
    parser.add_argument("--retry-wait", type=int, default=30)
    args = parser.parse_args()

    if args.batch_size < 1 or args.workers < 1 or args.retry_rounds < 0:
        parser.error("batch-size/workers must be positive and retry-rounds cannot be negative")

    print("Loading NSE + BSE cash-equity universe...", flush=True)
    universe, warnings = load_full_universe()
    if universe is None or universe.empty:
        raise RuntimeError("The exchange universe loaded zero stocks.")
    print(f"Loaded {len(universe):,} unique exchange rows.", flush=True)
    for warning in warnings:
        print("Universe note:", warning, flush=True)

    previous_processed = -1
    while True:
        _, summary, _ = scan_batch(
            universe,
            batch_size=args.batch_size,
            retry_failed=False,
            workers=args.workers,
        )
        report(summary, "Initial pass")
        processed = int(summary.get("processed", 0))
        if int(summary.get("pending", 0)) == 0:
            break
        if processed <= previous_processed:
            print("No progress in this pass; stopping safely with checkpoint preserved.", flush=True)
            break
        previous_processed = processed

    for round_number in range(1, args.retry_rounds + 1):
        progress = load_progress() or {}
        records = progress.get("records", {})
        failed_before = sum(item.get("status") == "failed" for item in records.values())
        if failed_before == 0:
            break
        if round_number > 1 and args.retry_wait:
            print(f"Waiting {args.retry_wait}s before retry round {round_number}...", flush=True)
            time.sleep(args.retry_wait)

        print(f"Retry round {round_number}/{args.retry_rounds}: {failed_before:,} failed rows.", flush=True)
        _, summary, _ = scan_batch(
            universe,
            batch_size=max(args.batch_size, failed_before),
            retry_failed=True,
            workers=args.workers,
        )
        report(summary, f"Retry {round_number}")
        failed_after = int(summary.get("failed", 0))
        if failed_after >= failed_before:
            print("Retry round did not reduce failures; keeping the saved results and stopping retries.", flush=True)
            break

    final_state = load_progress() or {}
    final_records = final_state.get("records", {})
    analyzed = sum(item.get("status") == "analyzed" for item in final_records.values())
    failed = sum(item.get("status") == "failed" for item in final_records.values())
    pending = max(0, len(universe.drop_duplicates(["exchange", "symbol"])) - len(final_records))
    print("\nFINAL LOCAL SCAN CHECKPOINT", flush=True)
    print(f"Universe rows: {len(universe):,}", flush=True)
    print(f"Successfully analyzed: {analyzed:,}", flush=True)
    print(f"Failed / retryable: {failed:,}", flush=True)
    print(f"Not yet scanned: {pending:,}", flush=True)
    print(f"Saved file: scanner_progress.json", flush=True)
    if pending:
        print("Run this same command again later to resume the unscanned rows.", flush=True)
        return 2
    if failed:
        print("Some stocks remain failed; successful results are retained in the checkpoint.", flush=True)
        return 1
    print("All loaded universe rows were successfully analyzed.", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nStopped by user. Completed symbols are checkpointed; rerun to resume.", file=sys.stderr)
        raise SystemExit(130)
