from decimal import Decimal

import pytest

from buggy_order_processor import OrderResult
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
    assert len(out) == 1
    assert out[0]["order_id"] == "X1"
    assert out[0]["total"] == "95.00"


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
    assert result == [OrderResult(order_id="S1", total=Decimal("100.00"))]


# --- H-09 regression: malformed coupon raises ---
def test_buggy_coupon_missing_percent_raises() -> None:
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError):
        buggy_calc(items, "regular", {"expires_at": "2099-01-01"})


def test_buggy_coupon_out_of_range_raises() -> None:
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError):
        buggy_calc(items, "regular", {"percent": 150, "expires_at": "2099-01-01"})


# ---------------------------------------------------------------------------
# NEW REGRESSION TESTS for T-01, T-02, T-03, T-05
# ---------------------------------------------------------------------------

# --- T-01 regression: coupon not applied on expiry date itself ---
def test_coupon_not_applied_on_expiry_date_itself() -> None:
    """T-01: Coupon expiry boundary test (>= to >)."""
    from datetime import date

    today = date.today()
    items = [{"name": "A", "price": "100.00", "qty": 1}]

    # Coupon expires TODAY (should NOT be applied)
    coupon_today = {
        "percent": 50,
        "expires_at": today.isoformat(),
    }
    total_today = buggy_calc(items, "regular", coupon_today)
    assert total_today == Decimal("100.00"), (
        "Coupon should NOT be applied on expiry date"
    )

    # Coupon expires TOMORROW (should be applied)
    tomorrow = date(today.year, today.month, today.day + 1)
    coupon_tomorrow = {
        "percent": 50,
        "expires_at": tomorrow.isoformat(),
    }
    total_tomorrow = buggy_calc(items, "regular", coupon_tomorrow)
    assert total_tomorrow == Decimal("50.00"), (
        "Coupon should be applied if not yet expired"
    )


# --- T-02 regression: Decimal precision preserved in return ---
def test_decimal_precision_preserved_in_return() -> None:
    """T-02: Return value preserves Decimal precision via str(Decimal)."""
    orders = [
        {
            "id": "PRECISION_TEST",
            "items": [{"name": "Item", "price": "100.00", "qty": 1}],
            "customer_type": "premium",
            "coupon": None,
        }
    ]
    result = buggy_process(orders)
    assert len(result) == 1
    assert result[0].total == Decimal("95.00")
    # Verify no float rounding artifacts (str(Decimal) preserves exact value)
    assert str(result[0].total) == "95.00"


# --- T-03 regression: coupon percent non-numeric type guard ---
def test_coupon_percent_non_numeric_type_raises() -> None:
    """T-03: Non-numeric coupon percent types raise with clear message."""
    items = [{"name": "A", "price": "100.00", "qty": 1}]

    # Test dict type
    with pytest.raises(ValueError, match="coupon percent must be numeric"):
        buggy_calc(
            items,
            "regular",
            {"percent": {"nested": 10}, "expires_at": "2099-01-01"},
        )

    # Test list type
    with pytest.raises(ValueError, match="coupon percent must be numeric"):
        buggy_calc(
            items,
            "regular",
            {"percent": [10], "expires_at": "2099-01-01"},
        )

    # Test None type
    with pytest.raises(ValueError, match="coupon percent must be numeric"):
        buggy_calc(
            items,
            "regular",
            {"percent": None, "expires_at": "2099-01-01"},
        )

    # Verify coercible types still work
    # String should coerce fine
    total_str = buggy_calc(
        items,
        "regular",
        {"percent": "25", "expires_at": "2099-01-01"},
    )
    assert total_str == Decimal("75.00")

    # Int should coerce fine
    total_int = buggy_calc(
        items,
        "regular",
        {"percent": 25, "expires_at": "2099-01-01"},
    )
    assert total_int == Decimal("75.00")


# --- T-05 regression: process_orders returns OrderResult instances ---
def test_process_orders_returns_order_result_instances() -> None:
    """T-05: process_orders returns OrderResult dataclass instances."""
    orders = [
        {
            "id": "INSTANCE_TEST",
            "items": [{"name": "A", "price": "50.00", "qty": 1}],
            "customer_type": "regular",
        }
    ]
    result = buggy_process(orders)

    assert isinstance(result, list)
    assert len(result) == 1
    assert isinstance(result[0], OrderResult)
    assert result[0].order_id == "INSTANCE_TEST"
    assert result[0].total == Decimal("50.00")




# --- Additional coverage tests for error paths ---
def test_missing_item_keys() -> None:
    """Coverage: Item missing required keys."""
    items = [{"name": "A"}]  # missing price and qty
    with pytest.raises(ValueError, match="missing required keys"):
        buggy_calc(items, "regular")


def test_item_invalid_name() -> None:
    """Coverage: Item with empty/invalid name."""
    items = [{"name": "", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="invalid name"):
        buggy_calc(items, "regular")


def test_item_not_dict() -> None:
    """Coverage: Item is not a dict."""
    items = ["not a dict"]  # type: ignore[list-item]
    with pytest.raises(ValueError, match="must be a dict"):
        buggy_calc(items, "regular")  # type: ignore[arg-type]


def test_coupon_not_dict() -> None:
    """Coverage: Coupon is not a dict."""
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="coupon must be a dict"):
        buggy_calc(items, "regular", "not a dict")  # type: ignore[arg-type]


def test_total_negative_with_large_coupon() -> None:
    """Coverage: Total would be negative, clamped to 0."""
    # Very small price with 100% coupon should clamp to 0, not negative
    items = [{"name": "A", "price": "0.01", "qty": 1}]
    coupon = {"percent": 100, "expires_at": "2099-01-01"}
    total = buggy_calc(items, "regular", coupon)
    assert total == Decimal("0.00")


def test_orders_not_list() -> None:
    """Coverage: Orders is not a list."""
    with pytest.raises(ValueError, match="orders must be a list"):
        buggy_process("not a list")  # type: ignore[arg-type]


def test_order_not_dict() -> None:
    """Coverage: Order item is not a dict."""
    orders = ["not a dict"]  # type: ignore[list-item]
    with pytest.raises(ValueError, match="must be a dict"):
        buggy_process(orders)  # type: ignore[arg-type]


def test_order_missing_keys() -> None:
    """Coverage: Order missing required keys."""
    orders = [{"id": "X"}]  # missing items and customer_type
    with pytest.raises(ValueError, match="missing required keys"):
        buggy_process(orders)


def test_malformed_coupon_expiry() -> None:
    """Coverage: Coupon expiry in wrong format."""
    items = [{"name": "A", "price": "10.00", "qty": 1}]
    with pytest.raises(ValueError, match="Coupon expiry must be YYYY-MM-DD"):
        buggy_calc(items, "regular", {"percent": 10, "expires_at": "2099/01/01"})
