"""GitHub Actions background runner for the NSE/BSE scanner."""
import subprocess
import sys
from pathlib import Path

# When invoked as ``python scripts/background_scan.py``, Python places the
# scripts directory (not the repository root) first on sys.path. Add the
# repository root so top-level application modules resolve consistently.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from universe import load_full_universe
from scanner_engine import scan_batch, load_progress

BATCH_SIZE = 1000
WORKERS = 4
STATE_PATH = Path("scanner_progress.json")


def persist_checkpoint():
    if not STATE_PATH.exists():
        raise RuntimeError("Scanner checkpoint file was not created.")
    subprocess.run(["git", "add", str(STATE_PATH)], check=True)
    changed = subprocess.run(
        ["git", "diff", "--cached", "--quiet"],
        check=False,
    ).returncode == 1
    if not changed:
        return
    subprocess.run(
        ["git", "-c", "user.name=TraderPrp Scanner",
         "-c", "user.email=actions@users.noreply.github.com",
         "commit", "-m", "chore(scanner): save background scan checkpoint"],
        check=True,
    )
    subprocess.run(["git", "push", "origin", "HEAD:refs/heads/scanner-state"], check=True)


def main():
    universe, warnings = load_full_universe()
    print(f"Loaded {len(universe)} NSE/BSE symbols", flush=True)
    for warning in warnings:
        print(f"Universe note: {warning}", flush=True)

    # Resume unfinished symbols, checkpointing each batch to the repository.
    while True:
        _, summary, _ = scan_batch(
            universe, batch_size=BATCH_SIZE, retry_failed=False, workers=WORKERS
        )
        persist_checkpoint()
        print(f"Scan batch: {summary}", flush=True)
        if summary["pending"] == 0:
            break
        if summary["processed"] == 0:
            raise RuntimeError("Scanner made no progress; stopping rather than looping.")

    # One recovery pass for provider failures after the initial full pass.
    while True:
        _, summary, _ = scan_batch(
            universe, batch_size=BATCH_SIZE, retry_failed=True, workers=WORKERS
        )
        persist_checkpoint()
        print(f"Retry batch: {summary}", flush=True)
        if summary["failed"] == 0:
            break
        state = load_progress() or {}
        records = state.get("records", {})
        retryable = sum(
            1 for item in records.values()
            if item.get("status") == "failed" and int(item.get("retry_count", 0)) < 2
        )
        if retryable == 0:
            break
    final = load_progress() or {}
    records = final.get("records", {})
    analyzed = sum(x.get("status") == "analyzed" for x in records.values())
    failed = sum(x.get("status") == "failed" for x in records.values())
    print(f"FINAL: universe={len(universe)} analyzed={analyzed} failed={failed} records={len(records)}", flush=True)
    if analyzed + failed < len(universe):
        raise RuntimeError("Background scan ended before every universe symbol was recorded.")


if __name__ == "__main__":
    main()
