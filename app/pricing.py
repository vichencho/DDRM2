from collections.abc import Iterable
from decimal import Decimal, ROUND_HALF_UP

from app.models import ProductBrand

CENT = Decimal("0.01")


def wholesale_cart_total(lines: Iterable[tuple[ProductBrand, int]]) -> Decimal:
    return sum(
        (
            Decimal(
                option.proma_precio_mayor
                if option.proma_precio_mayor is not None
                else option.proma_precio_unitario
            )
            * quantity
            for option, quantity in lines
        ),
        Decimal("0.00"),
    )


def unit_price(
    brand_option: ProductBrand,
    quantity: int,
    *,
    wholesale_eligible: bool = False,
) -> Decimal:
    if quantity < 1:
        raise ValueError("quantity must be positive")
    if (
        wholesale_eligible
        and brand_option.proma_precio_mayor is not None
    ):
        return Decimal(brand_option.proma_precio_mayor).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
    return Decimal(brand_option.proma_precio_unitario).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def line_total(
    brand_option: ProductBrand,
    quantity: int,
    *,
    wholesale_eligible: bool = False,
) -> Decimal:
    return (
        unit_price(
            brand_option,
            quantity,
            wholesale_eligible=wholesale_eligible,
        )
        * quantity
    ).quantize(
        CENT, rounding=ROUND_HALF_UP
    )
