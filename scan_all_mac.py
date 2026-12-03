"""Run the complete NSE/BSE daily scanner locally without Streamlit reruns.

Run from the repository root:
    .venv/bin/python scan_all_mac.py
"""
import argparse
import csv
import sys
import time
from collections import Counter

from universe import load_full_universe
from scanner_engine import scan_batch, load_progress
from exchange_bhavcopy import load_exchange_history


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


def write_failure_audit(records):
    failures = [
        {
            "exchange": str(item.get("exchange", "")),
            "symbol": str(item.get("symbol", "")),
            "reason": str(item.get("reason", "") or "No failure reason recorded"),
            "retry_count": int(item.get("retry_count", 0)),
        }
        for item in records.values()
        if item.get("status") == "failed"
    ]
    failures.sort(key=lambda item: (item["exchange"], item["symbol"]))
    with open("scanner_failures.csv", "w", newline="", encoding="utf-8-sig") as output:
        writer = csv.DictWriter(
            output, fieldnames=["exchange", "symbol", "reason", "retry_count"]
        )
        writer.writeheader()
        writer.writerows(failures)

    print(f"Failure audit saved: scanner_failures.csv ({len(failures):,} rows)", flush=True)
    if failures:
        reason_counts = Counter(item["reason"] for item in failures)
        print("Most common remaining failure causes:", flush=True)
        for reason, count in reason_counts.most_common(15):
            print(f"  {count:>5,}  {reason}", flush=True)
    return len(failures)


def main():
    parser = argparse.ArgumentParser(
        description="Resume and complete the local NSE/BSE cash-equity scan."
    )
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--retry-rounds", type=int, default=2)
    parser.add_argument("--retry-wait", type=int, default=30)
    args = parser.parse_args()

    if args.batch_size < 1 or args.workers < 1 or args.retry_rounds < 0:
        parser.error("batch-size/workers must be positive and retry-rounds cannot be negative")

    print("Loading NSE + BSE cash-equity universe...", flush=True)
    universe, warnings = load_full_universe()
    if universe is None or universe.empty:
        raise RuntimeError("The exchange universe loaded zero stocks.")
    exchanges = set(universe["exchange"].astype(str).str.upper())
    if exchanges != {"NSE", "BSE"}:
        raise RuntimeError(
            "Refusing to scan an incomplete exchange universe: "
            + ", ".join(sorted(exchanges))
        )
    unique_total = len(universe.drop_duplicates(["exchange", "symbol"]))
    print(
        f"Loaded {unique_total:,} unique stocks "
        f"(NSE: {(universe['exchange'].astype(str).str.upper() == 'NSE').sum():,}; "
        f"BSE: {(universe['exchange'].astype(str).str.upper() == 'BSE').sum():,}).",
        flush=True,
    )
    for warning in warnings:
        print("Universe note:", warning, flush=True)

    print("Downloading official NSE and BSE daily bhavcopy history (exchange-wide files, not per-stock requests)...", flush=True)
    market_history = load_exchange_history()
    nse_count = sum(key.startswith("NSE:") for key in market_history)
    bse_count = sum(key.startswith("BSE:") for key in market_history)
    print(
        f"Official price history ready: {nse_count:,} NSE symbols and {bse_count:,} BSE scrips. "
        "No Yahoo Finance price requests are used by this scanner.",
        flush=True,
    )

    previous_processed = -1
    while True:
        _, summary, _ = scan_batch(
            universe,
            batch_size=args.batch_size,
            retry_failed=False,
            workers=args.workers,
            market_history=market_history,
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
            market_history=market_history,
        )
        report(summary, f"Retry {round_number}")
        failed_after = int(summary.get("failed", 0))
        if failed_after >= failed_before:
            print("Retry round did not reduce failures; keeping the saved results and stopping retries.", flush=True)
            break

    final_state = load_progress() or {}
    final_records = final_state.get("records", {})
    analyzed = sum(item.get("status") == "analyzed" for item in final_records.values())
    failed = write_failure_audit(final_records)
    pending = max(0, unique_total - len(final_records))
    unclassified = max(0, len(final_records) - analyzed - failed)

    print("\nFINAL LOCAL SCAN CHECKPOINT", flush=True)
    print(f"Universe rows: {unique_total:,}", flush=True)
    print(f"Successfully analyzed: {analyzed:,}", flush=True)
    print(f"Failed / retryable: {failed:,}", flush=True)
    print(f"Not yet scanned: {pending:,}", flush=True)
    print(f"Unclassified checkpoint records: {unclassified:,}", flush=True)
    print("Saved files: scanner_progress.json, scanner_failures.csv", flush=True)

    if pending or unclassified:
        print("Scan is incomplete. Resume with the same command; checkpoint is preserved.", flush=True)
        return 2
    if failed:
        print("Some stocks remain failed; inspect scanner_failures.csv. Successful results are retained.", flush=True)
        return 1
    print("All loaded NSE+BSE universe rows were successfully analyzed.", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nStopped by user. Completed symbols are checkpointed; rerun to resume.", file=sys.stderr)
        raise SystemExit(130)
