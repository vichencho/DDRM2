from collections.abc import Iterable
from decimal import Decimal, ROUND_HALF_UP
from typing import NamedTuple

from app.models import ProductBrand

CENT = Decimal("0.01")


class CustomerPriceComparison(NamedTuple):
    difference_usd: Decimal
    gain_percent: Decimal | None


def adjusted_price(price: Decimal, price_factor: Decimal) -> Decimal:
    if not price_factor.is_finite() or price_factor <= 0:
        raise ValueError("El factor de precio debe ser mayor que cero.")
    return (Decimal(price) * price_factor).quantize(CENT, rounding=ROUND_HALF_UP)


def customer_price_comparison(
    brand_option: ProductBrand,
    price_factor: Decimal,
) -> CustomerPriceComparison:
    if brand_option.proma_precio_mayor is None:
        raise ValueError("No hay un precio mayorista configurado.")
    difference = (
        adjusted_price(brand_option.proma_precio_unitario, price_factor)
        - adjusted_price(brand_option.proma_precio_mayor, price_factor)
    ).quantize(CENT, rounding=ROUND_HALF_UP)
    wholesale_price = adjusted_price(
        brand_option.proma_precio_mayor, price_factor
    )
    gain_percent = (
        (difference / wholesale_price * 100).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        if wholesale_price > 0
        else None
    )
    return CustomerPriceComparison(difference, gain_percent)


def wholesale_cart_total(
    lines: Iterable[tuple[ProductBrand, int]],
    price_factor: Decimal,
) -> Decimal:
    total = Decimal("0.00")
    for option, quantity in lines:
        total += unit_price(option, quantity, price_factor) * quantity
    return total


def unit_price(
    brand_option: ProductBrand,
    quantity: int,
    price_factor: Decimal,
) -> Decimal:
    if quantity < 1:
        raise ValueError("La cantidad debe ser mayor que cero.")
    if brand_option.proma_precio_mayor is None:
        raise ValueError("No hay un precio mayorista configurado.")
    return adjusted_price(brand_option.proma_precio_mayor, price_factor)


def line_total(
    brand_option: ProductBrand,
    quantity: int,
    price_factor: Decimal,
) -> Decimal:
    return (unit_price(brand_option, quantity, price_factor) * quantity).quantize(
        CENT, rounding=ROUND_HALF_UP
    )
