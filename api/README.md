# TraderPrp read-only API

This service is deliberately separate from Streamlit and does not alter the scanner engine.

## Run locally

From the repository root:

```bash
pip install -r requirements.txt
pip install -r api/requirements.txt
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

## Deploy

Build with `api/Dockerfile` from the repository root (Docker build context must be the repository root). The service reads the same verified checkpoint as the dashboard through `scanner_engine.load_progress()` and `snapshot_adapter.load_official_snapshot()`.

Set the service's start command to `uvicorn api.main:app --host 0.0.0.0 --port $PORT` if deploying without Docker. No GitHub token, broker credential, or write access is needed for these read-only endpoints.

## Endpoints

- `GET /v1/health`
- `GET /v1/snapshot`
- `GET /v1/recommendations?kind=intraday|swing&budget=under_500|under_1000|under_2000|above_2000`

The API fails closed with HTTP 503 when a verified official-source snapshot is unavailable. It does not create recommendations or fall back to third-party prices.
