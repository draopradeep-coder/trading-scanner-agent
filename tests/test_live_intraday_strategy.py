import numpy as np
import pandas as pd

from live_intraday_strategy import evaluate_live_setup


def make_bars():
    index = pd.date_range("2026-12-07 09:15", periods=45, freq="1min", tz="Asia/Kolkata")
    close = np.linspace(100.0, 105.0, len(index))
    frame = pd.DataFrame({
        "Open": close - 0.05,
        "High": close + 0.10,
        "Low": close - 0.10,
        "Close": close,
        "Volume": np.full(len(index), 1000.0),
    }, index=index)
    frame.iloc[-1, frame.columns.get_loc("Volume")] = 2500
    frame.iloc[-1, frame.columns.get_loc("High")] = 106.0
    return frame


def test_fresh_confirmed_breakout_returns_levels():
    bars = make_bars()
    now = pd.Timestamp("2026-12-07 10:00", tz="Asia/Kolkata")
    result = evaluate_live_setup(bars, now)
    assert result["status"] == "LONG SETUP"
    assert result["entry"] > result["stop_loss"]
    assert result["target1"] > result["entry"]
    assert result["target2"] > result["target1"]
    assert result["target3"] > result["target2"]


def test_stale_candles_cannot_generate_setup():
    result = evaluate_live_setup(
        make_bars(), pd.Timestamp("2026-12-07 10:10", tz="Asia/Kolkata")
    )
    assert result["status"] == "STALE"


def test_prior_day_candles_are_not_live():
    bars = make_bars()
    now = pd.Timestamp("2026-12-08 10:00", tz="Asia/Kolkata")
    assert evaluate_live_setup(bars, now)["status"] == "NO LIVE DATA"


def test_incomplete_current_minute_is_ignored():
    bars = make_bars()
    now = pd.Timestamp("2026-12-07 09:59:30", tz="Asia/Kolkata")
    result = evaluate_live_setup(bars, now)
    assert result["status"] == "WATCH"
    assert result["last_time"] == bars.index[-2]


def test_timezone_missing_is_rejected():
    bars = make_bars()
    bars.index = bars.index.tz_localize(None)
    result = evaluate_live_setup(
        bars, pd.Timestamp("2026-12-07 10:00", tz="Asia/Kolkata")
    )
    assert result["status"] == "NO DATA"


def test_invalid_ohlc_rows_are_removed():
    bars = make_bars()
    bars.iloc[-1, bars.columns.get_loc("High")] = 1.0
    result = evaluate_live_setup(
        bars, pd.Timestamp("2026-12-07 10:00", tz="Asia/Kolkata")
    )
    assert result["status"] != "LONG SETUP"


def test_outside_market_hours_cannot_generate_setup():
    bars = make_bars()
    after_close = pd.Timestamp("2026-12-07 15:31", tz="Asia/Kolkata")
    before_open = pd.Timestamp("2026-12-07 09:14", tz="Asia/Kolkata")
    weekend = pd.Timestamp("2026-12-12 10:00", tz="Asia/Kolkata")
    assert evaluate_live_setup(bars, after_close)["status"] == "OUTSIDE SESSION"
    assert evaluate_live_setup(bars, before_open)["status"] == "OUTSIDE SESSION"
    assert evaluate_live_setup(bars, weekend)["status"] == "OUTSIDE SESSION"
