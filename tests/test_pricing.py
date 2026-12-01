from decimal import Decimal

import pytest

from app.models import ProductBrand
from app.pricing import line_total, unit_price


def make_product_brand() -> ProductBrand:
    return ProductBrand(
        proma_precio_unitario=Decimal("10.00"),
        proma_precio_mayor=Decimal("8.25"),
        proma_cantidad_min_mayor=6,
        proma_existencia=20,
    )


def test_retail_price_applies_without_cart_wholesale_eligibility():
    assert unit_price(make_product_brand(), 6) == Decimal("10.00")


def test_wholesale_price_applies_when_cart_is_eligible():
    assert unit_price(make_product_brand(), 1, wholesale_eligible=True) == Decimal("8.25")
    assert (
        line_total(make_product_brand(), 1, wholesale_eligible=True)
        == Decimal("8.25")
    )


def test_products_without_wholesale_price_keep_retail_price():
    product = make_product_brand()
    product.proma_precio_mayor = None
    product.proma_cantidad_min_mayor = None

    assert unit_price(product, 8, wholesale_eligible=True) == Decimal("10.00")


@pytest.mark.parametrize("quantity", [0, -1])
def test_invalid_quantities_are_rejected(quantity):
    with pytest.raises(ValueError, match="positive"):
        unit_price(make_product_brand(), quantity)
