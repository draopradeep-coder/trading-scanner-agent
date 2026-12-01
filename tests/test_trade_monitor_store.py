import json
import trade_monitor_store as store

def test_save_and_load_trade_rows(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rows=[{"symbol":"ABC","entry":10}]
    store.save_trade_rows(rows)
    assert json.loads((tmp_path/store.STORE_FILE).read_text(encoding="utf-8"))==rows
    assert store.load_saved_trades()==rows
    assert not (tmp_path/(store.STORE_FILE+".tmp")).exists()

def test_missing_store_returns_empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert store.load_saved_trades()==[]
