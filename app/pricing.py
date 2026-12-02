from collections.abc import Iterable
from decimal import Decimal, ROUND_HALF_UP
from typing import NamedTuple

from app.models import ProductBrand

CENT = Decimal("0.01")


class CustomerPriceComparison(NamedTuple):
    difference_usd: Decimal
    gain_percent: Decimal | None


def customer_price_comparison(
    brand_option: ProductBrand,
) -> CustomerPriceComparison:
    if brand_option.proma_precio_mayor is None:
        raise ValueError("wholesale price is not configured")
    difference = (
        Decimal(brand_option.proma_precio_unitario)
        - Decimal(brand_option.proma_precio_mayor)
    ).quantize(CENT, rounding=ROUND_HALF_UP)
    gain_percent = (
        (difference / Decimal(brand_option.proma_precio_mayor) * 100).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        if brand_option.proma_precio_mayor > 0
        else None
    )
    return CustomerPriceComparison(difference, gain_percent)


def wholesale_cart_total(lines: Iterable[tuple[ProductBrand, int]]) -> Decimal:
    total = Decimal("0.00")
    for option, quantity in lines:
        if option.proma_precio_mayor is None:
            raise ValueError("wholesale price is not configured")
        total += Decimal(option.proma_precio_mayor) * quantity
    return total


def unit_price(brand_option: ProductBrand, quantity: int) -> Decimal:
    if quantity < 1:
        raise ValueError("quantity must be positive")
    if brand_option.proma_precio_mayor is None:
        raise ValueError("wholesale price is not configured")
    return Decimal(brand_option.proma_precio_mayor).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def line_total(brand_option: ProductBrand, quantity: int) -> Decimal:
    return (unit_price(brand_option, quantity) * quantity).quantize(
        CENT, rounding=ROUND_HALF_UP
    )
