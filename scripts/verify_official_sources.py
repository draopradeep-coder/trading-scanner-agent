"""Preflight the official NSE and BSE daily bhavcopy sources on this Mac."""
from datetime import date, timedelta

import requests

from exchange_bhavcopy import _download_day
from universe import load_full_universe


def main():
    universe, notes = load_full_universe()
    print(f"Loaded exchange universe: {len(universe):,} rows")
    for note in notes:
        print("Universe note:", note)

    session = requests.Session()
    today = date.today()
    try:
        for exchange in ("NSE", "BSE"):
            expected = set(
                universe.loc[universe["exchange"].astype(str).str.upper() == exchange, "symbol"]
                .astype(str).str.strip().str.upper()
            )
            frame = None
            archive_date = None
            errors = []
            for offset in range(15):
                day = today - timedelta(days=offset)
                if day.weekday() >= 5:
                    continue
                try:
                    candidate = _download_day(session, exchange, day)
                    if candidate is not None and not candidate.empty:
                        frame = candidate
                        archive_date = day
                        break
                except Exception as exc:
                    errors.append(f"{day:%Y-%m-%d}: {str(exc)[:160]}")
            if frame is None:
                raise RuntimeError(
                    f"{exchange}: no official daily bhavcopy found in the last 15 calendar days. "
                    + " | ".join(errors[-3:])
                )
            available = set(frame["Symbol"].astype(str).str.strip().str.upper())
            overlap = len(expected.intersection(available))
            print(
                f"{exchange} official bhavcopy OK: {archive_date:%Y-%m-%d}; "
                f"{len(frame):,} rows; {len(available):,} unique symbols; "
                f"{overlap:,} match current exchange universe."
            )
            if overlap == 0:
                raise RuntimeError(
                    f"{exchange}: official bhavcopy parsed, but no symbols matched the loaded universe. "
                    "Refusing to start a full scan with an unverified symbol key."
                )
    finally:
        session.close()

    print("Official NSE and BSE price sources passed the local preflight.")
    print("This verifies source access and symbol matching only; it does not run the full scan.")


if __name__ == "__main__":
    main()
