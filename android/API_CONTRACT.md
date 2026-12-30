# TraderPrp mobile API contract (v1)

All endpoints use HTTPS and return JSON. No broker order placement is in scope.

## Public read-only endpoints

### GET /v1/health

```json
{"status":"ok","service":"traderprp-api","api_version":"v1"}
```

### GET /v1/snapshot

Returns the latest verified official-source snapshot. The API adapter maps the existing scanner checkpoint through the same canonical rules used by the Streamlit dashboard.

```json
{
  "scan_date":"YYYY-MM-DD",
  "source":"NSE+BSE official UDiFF bhavcopy",
  "data_type":"official_eod",
  "last_updated":"ISO-8601 timestamp",
  "scan_status":"complete",
  "coverage":{"universe":0,"analysed":0,"failed":0,"pending":0},
  "intraday":[],
  "swing":[],
  "intraday_budget_pool":[],
  "swing_budget_pool":[]
}
```

Each recommendation includes company, symbol, exchange, score, stars, price, entry reference, stop-loss, T1/T2/T3, risk/reward, RSI, ATR, trend, breakout, volume ratio, reason, risks, setup, and data timestamp when available.

### GET /v1/recommendations?kind=intraday|swing&budget=under_500|under_1000|under_2000|above_2000

Returns no more than 10 ranked rows after applying the selected budget filter. Price bands use strict boundaries: <500, <1000, <2000, and >2000. The response includes the selected filter and the price reference date.

## Authenticated endpoints (later phase)

- GET/PUT /v1/me/watchlist
- GET/POST /v1/me/paper-trades
- POST /v1/device-tokens for push-notification registration

User-specific endpoints require short-lived access tokens. Secrets must never be embedded in the APK or committed to Git. Push alerts are informational and must include the underlying EOD/delayed data timestamp.

## Error behavior

Use standard HTTP status codes and a JSON error body:
`{"error":{"code":"SNAPSHOT_UNAVAILABLE","message":"Latest verified scanner snapshot is unavailable."}}`

Never silently substitute stale data. Include `data_type`, `scan_date`, and `last_updated` in every successful snapshot response.
