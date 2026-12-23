# TraderPrp Android app

Native Android client foundation for TraderPrp. This project is intentionally separate from the Streamlit dashboard and is developed on `feature/native-android-app`.

## Architecture

- Android: Kotlin + Jetpack Compose, Material 3, single-activity app.
- Backend: a separately hosted HTTPS API. The current API is read-only and does not yet implement user authentication; do not add private user data or write actions until authentication is added. The Android app must not scrape Streamlit HTML or contain GitHub tokens/secrets.
- Existing scanner: remains the source of NSE/BSE official UDiFF end-of-day research data.
- Data contract: read-only snapshot endpoints first; authenticated user-specific watchlists and paper-trade actions later.
- PWA: optional short-term installable shell; it is not a substitute for the native app.

## Current status

The native client is wired to the read-only API for snapshot metadata, Intraday/Swing recommendations, refresh, and budget filters. It is not yet usable with live app data because the API has not been deployed and the Android build/device test is not complete. API hosting, end-to-end comparison with the Streamlit dashboard, signing, and device installation are still required.

## Build

Open the `android/` directory in Android Studio (Hedgehog or newer) with JDK 17 and Android SDK 35 installed. Set the Gradle project property `TRADERPRP_API_BASE_URL` to the HTTPS base URL of the deployed API, ending in a slash. The API must implement the contract in `API_CONTRACT.md`.

## Safety and data freshness

Scanner recommendations are based on official daily exchange bhavcopy data, not a live tick feed. The app must visibly display the source, scan date, and last-updated timestamp. It must never present EOD levels as live entry triggers.
