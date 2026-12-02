"""Live connectivity and schema test for NSE's official UDiFF cash-market bhavcopy."""
from datetime import date, timedelta
from io import BytesIO, TextIOWrapper
from zipfile import ZipFile
import csv
import requests

BASE = "https://nsearchives.nseindia.com/content/cm"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Referer": "https://www.nseindia.com/all-reports",
}
REQUIRED = {"TckrSymb", "TradDt", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol"}

def main():
    session = requests.Session()
    session.headers.update(HEADERS)
    today = date.today()
    checked = []
    for offset in range(0, 12):
        day = today - timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        stamp = day.strftime("%Y%m%d")
        filename = f"BhavCopy_NSE_CM_0_0_0_{stamp}_F_0000.csv.zip"
        url = f"{BASE}/{filename}"
        try:
            response = session.get(url, timeout=30)
            checked.append(f"{stamp}:{response.status_code}:{len(response.content)}")
            if response.status_code != 200 or not response.content.startswith(b"PK"):
                continue
            with ZipFile(BytesIO(response.content)) as archive:
                csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
                if not csv_names:
                    raise RuntimeError("ZIP contains no CSV file")
                with archive.open(csv_names[0]) as raw:
                    reader = csv.DictReader(TextIOWrapper(raw, encoding="utf-8-sig"))
                    columns = set(reader.fieldnames or [])
                    missing = REQUIRED - columns
                    if missing:
                        raise RuntimeError(f"Unexpected UDiFF schema; missing={sorted(missing)}; columns={sorted(columns)}")
                    sample = next((row for row in reader if row.get("TckrSymb") and row.get("SctySrs") == "EQ"), None)
                    if sample is None:
                        raise RuntimeError("Archive parsed but no EQ sample row was found")
                    print(f"NSE_SOURCE_TEST=PASS")
                    print(f"TRADE_DATE={stamp}")
                    print(f"ZIP_BYTES={len(response.content)}")
                    print(f"CSV_COLUMNS={','.join(sorted(columns))}")
                    print("SAMPLE_EQ=" + repr({key: sample.get(key) for key in sorted(REQUIRED)}))
                    return
        except Exception as exc:
            print(f"CHECK_ERROR={stamp}:{type(exc).__name__}:{exc}")
    raise RuntimeError("No valid recent NSE UDiFF archive found. Checks: " + ";".join(checked))

if __name__ == "__main__":
    main()
