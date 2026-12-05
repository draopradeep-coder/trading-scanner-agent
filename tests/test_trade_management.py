from trade_management import update_trade_status


def test_target_milestones_are_preserved_after_price_retraces():
    first = update_trade_status(100, 95, [105, 110, 115], 106, remaining_qty=10)
    assert first["targets_reached"] == [1]
    later = update_trade_status(
        100, 95, [105, 110, 115], 102, remaining_qty=10,
        previous_targets_reached=first["targets_reached"],
    )
    assert later["targets_reached"] == [1]
    assert later["status"] == "TARGET 1 REACHED"
    assert later["targets_reached_this_update"] == []


def test_target_milestones_accumulate_without_repeating_current_hits():
    first = update_trade_status(100, 95, [105, 110, 115], 111)
    later = update_trade_status(
        100, 95, [105, 110, 115], 116,
        previous_targets_reached=first["targets_reached"],
    )
    assert later["targets_reached"] == [1, 2, 3]
    assert later["targets_reached_this_update"] == [1, 2, 3]
    assert later["status"] == "TARGET 3 REACHED"


def test_invalid_target_order_is_rejected():
    result = update_trade_status(100, 95, [110, 105, 115], 106)
    assert result["status"].startswith("Invalid")
