from decimal import Decimal

import pytest

from app.models import ProductBrand
from app.pricing import (
    customer_price_comparison,
    line_total,
    unit_price,
    wholesale_cart_total,
)


def make_product_brand() -> ProductBrand:
    return ProductBrand(
        proma_precio_unitario=Decimal("10.00"),
        proma_precio_mayor=Decimal("8.25"),
        proma_cantidad_min_mayor=6,
        proma_existencia=20,
    )


def test_sales_always_use_wholesale_price_and_ignore_legacy_minimum_quantity():
    option = make_product_brand()
    price_factor = Decimal("1.00")

    assert unit_price(option, 1, price_factor) == Decimal("8.25")
    assert line_total(option, 3, price_factor) == Decimal("24.75")
    assert wholesale_cart_total([(option, 3)], price_factor) == Decimal("24.75")


def test_final_prices_apply_parallel_to_bcv_factor():
    option = make_product_brand()
    price_factor = Decimal("1.50")

    assert unit_price(option, 1, price_factor) == Decimal("12.38")
    assert line_total(option, 2, price_factor) == Decimal("24.76")
    assert wholesale_cart_total([(option, 2)], price_factor) == Decimal("24.76")
    comparison = customer_price_comparison(option, price_factor)
    assert comparison.difference_usd == Decimal("2.62")
    assert comparison.gain_percent == Decimal("21.16")


def test_missing_wholesale_price_is_not_sellable():
    option = make_product_brand()
    option.proma_precio_mayor = None

    with pytest.raises(ValueError, match="wholesale price is not configured"):
        unit_price(option, 1, Decimal("1.00"))
    with pytest.raises(ValueError, match="wholesale price is not configured"):
        wholesale_cart_total([(option, 1)], Decimal("1.00"))


def test_customer_gain_compares_retail_with_wholesale_price():
    comparison = customer_price_comparison(make_product_brand(), Decimal("1.00"))

    assert comparison.difference_usd == Decimal("1.75")
    assert comparison.gain_percent == Decimal("21.21")


def test_zero_wholesale_price_has_no_calculable_gain_percentage():
    option = make_product_brand()
    option.proma_precio_mayor = Decimal("0.00")

    comparison = customer_price_comparison(option, Decimal("1.00"))

    assert comparison.difference_usd == Decimal("10.00")
    assert comparison.gain_percent is None


@pytest.mark.parametrize("quantity", [0, -1])
def test_invalid_quantities_are_rejected(quantity):
    with pytest.raises(ValueError, match="positive"):
        unit_price(make_product_brand(), quantity, Decimal("1.00"))
