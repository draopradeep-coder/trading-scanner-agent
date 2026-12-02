"""Probe NSE's official per-security historical price/volume API before choosing the bulk archive strategy."""
from datetime import date, timedelta
import requests

BASE = "https://www.nseindia.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/report-detail/eq_security",
    "Origin": BASE,
    "Connection": "keep-alive",
}

def main():
    session = requests.Session()
    session.headers.update(HEADERS)
    home = session.get(BASE + "/report-detail/eq_security", timeout=(10, 25))
    print(f"NSE_PAGE_STATUS={home.status_code} COOKIES={len(session.cookies)}")
    end = date.today()
    start = end - timedelta(days=14)
    params = {
        "from": start.strftime("%d-%m-%Y"),
        "to": end.strftime("%d-%m-%Y"),
        "symbol": "SBIN",
        "dataType": "priceVolumeDeliverable",
        "series": "EQ",
    }
    url = BASE + "/api/historical/securityArchives"
    response = session.get(url, params=params, headers=HEADERS, timeout=(10, 35))
    print(f"HISTORY_STATUS={response.status_code}")
    print(f"HISTORY_CONTENT_TYPE={response.headers.get('content-type', '')}")
    print(f"HISTORY_BYTES={len(response.content)}")
    if response.status_code != 200:
        raise RuntimeError(f"NSE security history API returned HTTP {response.status_code}: {response.text[:300]}")
    content_type = response.headers.get("content-type", "").lower()
    if "json" in content_type:
        payload = response.json()
        rows = payload.get("data", []) if isinstance(payload, dict) else []
        if not rows:
            raise RuntimeError("NSE security history API returned JSON but no data rows")
        print(f"HISTORY_FORMAT=JSON ROWS={len(rows)} SAMPLE={rows[0]}")
    else:
        body = response.content[:500].decode("utf-8", errors="replace")
        if "text/html" in content_type or "<html" in body.lower() or "<!doctype html" in body.lower():
            raise RuntimeError("NSE history endpoint returned HTML, not historical data: " + body[:220].replace("\\n", " "))
        raise RuntimeError(f"Unexpected history response type {content_type!r}; expected JSON/CSV data, got {body[:220]!r}")
    print("NSE_SECURITY_HISTORY_TEST=PASS")

if __name__ == "__main__":
    main()
