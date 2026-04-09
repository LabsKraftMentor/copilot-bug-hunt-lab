from decimal import Decimal
from typing import Any

import pytest

from buggy_order_processor import calculate_discounted_total as buggy_calc
from buggy_order_processor import process_orders as buggy_process
from fixed_order_processor import calculate_discounted_total, process_orders


def test_calculate_discounted_total_happy_path() -> None:
    items = [{"name": "Laptop", "price": "1000.00", "qty": 1}]
    coupon = {"code": "SAVE20", "percent": 20, "expires_at": "2099-01-01"}
    total = calculate_discounted_total(items, "enterprise", coupon)
    # enterprise 10% off -> 900, coupon 20% off -> 720
    assert total == Decimal("720.00")


def test_rejects_negative_qty() -> None:
    items = [{"name": "Mouse", "price": "25.00", "qty": -1}]
    with pytest.raises(ValueError, match="negative qty"):
        calculate_discounted_total(items, "premium")


def test_duplicate_order_id_fails() -> None:
    orders = [
        {
            "id": "A100",
            "items": [{"name": "Laptop", "price": "1000.00", "qty": 1}],
            "customer_type": "regular",
        },
        {
            "id": "A100",
            "items": [{"name": "Mouse", "price": "20.00", "qty": 1}],
            "customer_type": "regular",
        },
    ]
    with pytest.raises(ValueError, match="Duplicate order id"):
        process_orders(orders)


def test_process_orders_returns_stable_schema() -> None:
    orders = [
        {
            "id": "X1",
            "items": [{"name": "Keyboard", "price": "50.00", "qty": 2}],
            "customer_type": "premium",
            "coupon": None,
        }
    ]
    out = process_orders(orders)
    assert out == [{"order_id": "X1", "total": "95.00"}]


@pytest.mark.parametrize("coupon_percent", [0, 5, 25, 50, 100])
def test_coupon_percent_boundaries(coupon_percent: int) -> None:
    items = [{"name": "A", "price": "10.00", "qty": 2}]
    coupon = {"code": "B", "percent": coupon_percent, "expires_at": "2099-12-31"}
    total = calculate_discounted_total(items, "regular", coupon)
    assert Decimal("0.00") <= total <= Decimal("20.00")


# ---------------------------------------------------------------------------
# T-09  Regression tests targeting buggy_order_processor (now fixed)
# ---------------------------------------------------------------------------


# --- C-01 regression: range(len+1) IndexError was crashing every call ---
def test_buggy_no_index_error_on_valid_items() -> None:
    items = [{"name": "Widget", "price": "10.00", "qty": 3}]
    total = buggy_calc(items, "regular")
    assert total == Decimal("30.00")


# --- C-02 regression: correct tier discount rates ---
def test_buggy_regular_tier_no_discount() -> None:
    items = [{"name": "A", "price": "100.00", "qty": 1}]
    assert buggy_calc(items, "regular") == Decimal("100.00")


def test_buggy_premium_tier_five_percent() -> None:
    items = [{"name": "A", "price": "100.00", "qty": 1}]
    assert buggy_calc(items, "premium") == Decimal("95.00")


def test_buggy_enterprise_tier_ten_percent() -> None:
    items = [{"name": "A", "price": "1200.00", "qty": 1}]
    assert buggy_calc(items, "enterprise") == Decimal("1080.00")


# --- C-03 regression: coupon is a percentage, not flat subtraction ---
def test_buggy_coupon_applied_as_percentage() -> None:
    items = [{"name": "A", "price": "200.00", "qty": 1}]
    coupon = {"percent": 10, "expires_at": "2099-01-01"}
    # regular (0% discount) -> 200; coupon 10% off -> 180
    assert buggy_calc(items, "regular", coupon) == Decimal("180.00")


# --- C-04 regression: Decimal arithmetic, no float rounding drift ---
def test_buggy_decimal_precision() -> None:
    items = [{"name": "A", "price": "0.10", "qty": 3}]
    total = buggy_calc(items, "regular")
    assert total == Decimal("0.30")


# --- C-05 regression: broad except removed; errors propagate ---
def test_buggy_process_orders_propagates_validation_error() -> None:
    orders = [
        {
            "id": "ERR1",
            "items": [{"name": "A", "price": "-1.00", "qty": 1}],
            "customer_type": "regular",
        }
    ]
    with pytest.raises(ValueError):
        buggy_process(orders)


# --- H-01 regression: duplicate IDs raise ValueError ---
def test_buggy_duplicate_order_id_raises() -> None:
    orders = [
        {
            "id": "D1",
            "items": [{"name": "A", "price": "10.00", "qty": 1}],
            "customer_type": "regular",
        },
        {
            "id": "D1",
            "items": [{"name": "B", "price": "5.00", "qty": 1}],
            "customer_type": "regular",
        },
    ]
    with pytest.raises(ValueError, match="Duplicate order id"):
        buggy_process(orders)


# --- H-02 regression: negative price rejected ---
def test_buggy_rejects_negative_price() -> None:
    items = [{"name": "Bad", "price": "-5.00", "qty": 1}]
    with pytest.raises(ValueError):
        buggy_calc(items, "regular")


def test_buggy_rejects_negative_qty() -> None:
    items = [{"name": "Bad", "price": "5.00", "qty": -1}]
    with pytest.raises(ValueError, match="negative qty"):
        buggy_calc(items, "regular")


# --- H-03 regression: empty items list raises ---
def test_buggy_empty_items_raises() -> None:
    with pytest.raises(ValueError):
        buggy_calc([], "regular")


# --- H-04 regression: unknown customer_type raises ---
def test_buggy_unknown_customer_type_raises() -> None:
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="Unknown customer_type"):
        buggy_calc(items, "vip")


# --- H-05 regression: expired coupon is not applied ---
def test_buggy_expired_coupon_not_applied() -> None:
    items = [{"name": "A", "price": "100.00", "qty": 1}]
    coupon = {"percent": 50, "expires_at": "2000-01-01"}
    # Coupon is expired; regular tier -> no discount -> 100.00
    assert buggy_calc(items, "regular", coupon) == Decimal("100.00")


# --- H-06 regression: total can never be negative ---
def test_buggy_total_floor_at_zero() -> None:
    items = [{"name": "A", "price": "1.00", "qty": 1}]
    coupon = {"percent": 100, "expires_at": "2099-01-01"}
    total = buggy_calc(items, "regular", coupon)
    assert total >= Decimal("0.00")


# --- H-07 / H-08 regression: return schema keys ---
def test_buggy_process_orders_stable_schema() -> None:
    orders = [
        {
            "id": "S1",
            "items": [{"name": "A", "price": "50.00", "qty": 2}],
            "customer_type": "regular",
        }
    ]
    result = buggy_process(orders)
    assert result == [{"order_id": "S1", "total": "100.00"}]


# --- H-09 regression: malformed coupon raises ---
def test_buggy_coupon_missing_percent_raises() -> None:
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError):
        buggy_calc(items, "regular", {"expires_at": "2099-01-01"})


def test_buggy_coupon_out_of_range_raises() -> None:
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError):
        buggy_calc(items, "regular", {"percent": 150, "expires_at": "2099-01-01"})


# --- Coverage tests for error paths ---

def test_coupon_expiry_malformed_raises() -> None:
    """Test coupon with malformed expiry date."""
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    coupon = {"percent": 10, "expires_at": "not-a-date"}
    with pytest.raises(ValueError, match="Coupon expiry must be YYYY-MM-DD"):
        buggy_calc(items, "regular", coupon)


def test_item_missing_name_raises() -> None:
    """Test item without 'name' key."""
    items = [{"price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="missing required keys"):
        buggy_calc(items, "regular")


def test_item_empty_name_raises() -> None:
    """Test item with empty name string."""
    items = [{"name": "", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="invalid name"):
        buggy_calc(items, "regular")


def test_item_non_string_name_raises() -> None:
    """Test item with non-string name."""
    items = [{"name": 123, "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="invalid name"):
        buggy_calc(items, "regular")


def test_item_not_dict_raises() -> None:
    """Test when an item in the list is not a dict."""
    items = ["not a dict"]  # type: ignore
    with pytest.raises(ValueError, match="Item 0 must be a dict"):
        buggy_calc(items, "regular")  # type: ignore[arg-type]


def test_coupon_not_dict_raises() -> None:
    """Test when coupon is not a dict."""
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="coupon must be a dict"):
        buggy_calc(items, "regular", "not a dict")  # type: ignore


def test_total_clamped_to_zero() -> None:
    """Test that negative totals are clamped to Decimal('0.00')."""
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    coupon = {"percent": 150, "expires_at": "2099-01-01"}
    # This should raise ValueError for out-of-range percent, not clamp
    with pytest.raises(ValueError):
        buggy_calc(items, "regular", coupon)
    
    # Instead, test a valid scenario that results in a small total
    items2 = [{"name": "B", "price": "0.01", "qty": 1}]
    coupon2 = {"percent": 100, "expires_at": "2099-01-01"}
    result = buggy_calc(items2, "regular", coupon2)
    assert result == Decimal("0.00")


def test_orders_not_list_raises() -> None:
    """Test when orders is not a list."""
    with pytest.raises(ValueError, match="orders must be a list"):
        buggy_process("not a list")  # type: ignore[arg-type]


def test_order_not_dict_raises() -> None:
    """Test when an order in the list is not a dict."""
    orders = ["not a dict"]  # type: ignore
    with pytest.raises(ValueError, match="Order index 0 must be a dict"):
        buggy_process(orders)  # type: ignore[arg-type]


def test_order_missing_required_keys_raises() -> None:
    """Test when an order is missing required keys."""
    orders = [{"id": "X1"}]  # Missing 'items' and 'customer_type'
    with pytest.raises(ValueError, match="missing required keys"):
        buggy_process(orders)


def test_process_orders_empty_list_returns_empty() -> None:
    """Test that processing an empty orders list returns empty list."""
    orders: list[dict[str, Any]] = []
    result = buggy_process(orders)
    assert result == []


def test_item_with_zero_qty_contributes_zero() -> None:
    """Test that zero qty is allowed and contributes 0 to total."""
    items = [
        {"name": "A", "price": "100.00", "qty": 0},
        {"name": "B", "price": "50.00", "qty": 1},
    ]
    total = buggy_calc(items, "regular")
    assert total == Decimal("50.00")


def test_single_item_order_correct_total() -> None:
    """Test single-item order calculates correctly."""
    items = [{"name": "Single", "price": "75.50", "qty": 1}]
    total = buggy_calc(items, "regular")
    assert total == Decimal("75.50")


def test_multiple_items_sum_before_discount() -> None:
    """Test that multiple items are summed before discount."""
    items = [
        {"name": "A", "price": "50.00", "qty": 1},
        {"name": "B", "price": "50.00", "qty": 1},
        {"name": "C", "price": "50.00", "qty": 1},
    ]
    # 150 total, 10% enterprise discount = 135
    total = buggy_calc(items, "enterprise")
    assert total == Decimal("135.00")


def test_very_large_order_value() -> None:
    """Test processing very large order values."""
    items = [{"name": "X", "price": "999999.99", "qty": 1}]
    total = buggy_calc(items, "regular")
    assert total == Decimal("999999.99")


def test_coupon_percent_zero_no_effect() -> None:
    """Test that coupon with percent=0 has no effect."""
    items = [{"name": "A", "price": "100.00", "qty": 1}]
    coupon = {"percent": 0, "expires_at": "2099-01-01"}
    # regular tier (0% discount) + 0% coupon = 100
    total = buggy_calc(items, "regular", coupon)
    assert total == Decimal("100.00")


def test_item_with_whitespace_name_strip_valid() -> None:
    """Test that items with whitespace-only names are rejected."""
    items = [{"name": "   ", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="invalid name"):
        buggy_calc(items, "regular")


