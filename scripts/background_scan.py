"""GitHub Actions background runner for the NSE/BSE scanner."""
import json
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
from scanner_engine import scan_batch, load_progress, _saved_data_date, _get_official_market_history
import pandas as pd

BATCH_SIZE = 1000
WORKERS = 4
STATE_PATH = Path("scanner_progress.json")
SNAPSHOT_PATH = Path("scanner_snapshot.json")


def _fresh_nse_snapshot_rows(state):
    """Return only current-session NSE candidates for the dashboard snapshot."""
    scan_date = str(state.get("scan_date") or "")
    records = state.get("records", {})
    rows = []
    for item in records.values():
        if (
            not isinstance(item, dict)
            or item.get("status") != "analyzed"
            or not item.get("candidate")
            or str(item.get("exchange", "")).upper() != "NSE"
            or not isinstance(item.get("result"), dict)
        ):
            continue
        result_date = _saved_data_date(item["result"].get("data_date"))
        if result_date is None or result_date.isoformat() != scan_date:
            continue
        rows.append(item)
    rows.sort(
        key=lambda item: (
            float(item["result"].get("score", 0) or 0),
            float(item["result"].get("volume_ratio", 0) or 0),
        ),
        reverse=True,
    )
    return rows[:1500]


def persist_checkpoint():
    if not STATE_PATH.exists():
        raise RuntimeError("Scanner checkpoint file was not created.")

    def git(*args, check=True):
        return subprocess.run(["git", *args], check=check, text=True, capture_output=True)

    # Keep the Cloud-facing NSE feed compact instead of downloading the full universe.
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    records = state.get("records", {})
    # The compact dashboard feed must never be filled with stale,
    # non-candidate or undated rows merely because they have high old scores.
    nse_rows = _fresh_nse_snapshot_rows(state)
    snapshot = {"scan_date": state.get("scan_date"), "updated": state.get("updated"), "data_source": state.get("data_source"), "universe_total": state.get("universe_total"), "records": nse_rows[:1500]}
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")

    def commit_state():
        git("add", str(STATE_PATH), str(SNAPSHOT_PATH))
        changed = git("diff", "--cached", "--quiet", check=False).returncode == 1
        if changed:
            git("-c", "user.name=TraderPrp Scanner",
                "-c", "user.email=actions@users.noreply.github.com",
                "commit", "-m", "chore(scanner): save background scan checkpoint")

    commit_state()
    for attempt in range(1, 6):
        pushed = git("push", "origin", "HEAD:refs/heads/scanner-state", check=False)
        if pushed.returncode == 0:
            return
        if attempt == 5:
            raise RuntimeError("Could not publish scanner checkpoint after 5 attempts: " + pushed.stderr[-1200:])

        # Another writer advanced scanner-state. Fetch it, merge records by
        # canonical exchange:symbol key, then create a new commit on its tip.
        git("fetch", "origin", "scanner-state")
        local_state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        remote_text = subprocess.check_output(
            ["git", "show", "origin/scanner-state:scanner_progress.json"], text=True
        )
        remote_state = json.loads(remote_text)
        local_records = local_state.get("records", {})
        remote_records = remote_state.get("records", {})
        merged = dict(remote_records)
        for key, local_record in local_records.items():
            remote_record = merged.get(key)
            if remote_record is None:
                merged[key] = local_record
                continue
            local_status = local_record.get("status")
            remote_status = remote_record.get("status")
            if local_status == "analyzed" and remote_status != "analyzed":
                merged[key] = local_record
            elif local_status == remote_status and int(local_record.get("retry_count", 0)) > int(remote_record.get("retry_count", 0)):
                merged[key] = local_record

        combined = dict(remote_state)
        combined.update({k: v for k, v in local_state.items() if k not in ("records", "updated")})
        combined["records"] = merged
        combined["updated"] = local_state.get("updated") or remote_state.get("updated")
        STATE_PATH.write_text(json.dumps(combined, ensure_ascii=False), encoding="utf-8")
        git("reset", "--hard", "origin/scanner-state")
        # reset restores the remote checkpoint; write the merged checkpoint again.
        STATE_PATH.write_text(json.dumps(combined, ensure_ascii=False), encoding="utf-8")
        commit_state()


def main():
    universe, warnings = load_full_universe()
    print(f"Loaded {len(universe)} NSE/BSE symbols", flush=True)
    for warning in warnings:
        print(f"Universe note: {warning}", flush=True)

    # Log exchange-wide coverage before scanning. This makes a tiny/truncated
    # latest-day payload visible instead of letting one security advance the
    # shared market date for the entire 7,000+ symbol universe.
    market_history = _get_official_market_history()
    for exchange in ("NSE", "BSE"):
        exchange_frames = [
            frame for key, frame in market_history.items()
            if key.partition(":")[0].upper() == exchange and isinstance(frame, pd.DataFrame) and not frame.empty
        ]
        if not exchange_frames:
            print(f"Official history {exchange}: no usable security histories", flush=True)
            continue
        dates = pd.concat([pd.to_datetime(frame["Date"], errors="coerce") for frame in exchange_frames]).dropna()
        latest = dates.max().date()
        latest_securities = sum(
            pd.to_datetime(frame["Date"], errors="coerce").max().date() == latest
            for frame in exchange_frames
        )
        print(
            f"Official history {exchange}: securities={len(exchange_frames)}, "
            f"rows={sum(len(frame) for frame in exchange_frames)}, "
            f"sessions={dates.dt.date.nunique()}, latest={latest.isoformat()}, "
            f"securities_on_latest_session={latest_securities}",
            flush=True,
        )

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
