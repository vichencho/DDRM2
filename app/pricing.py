from decimal import Decimal, ROUND_HALF_UP

from app.models import ProductBrand

CENT = Decimal("0.01")


def unit_price(brand_option: ProductBrand, quantity: int) -> Decimal:
    if quantity < 1:
        raise ValueError("quantity must be positive")
    if (
        brand_option.proma_precio_mayor is not None
        and brand_option.proma_cantidad_min_mayor is not None
        and quantity >= brand_option.proma_cantidad_min_mayor
    ):
        return Decimal(brand_option.proma_precio_mayor).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
    return Decimal(brand_option.proma_precio_unitario).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def line_total(brand_option: ProductBrand, quantity: int) -> Decimal:
    return (unit_price(brand_option, quantity) * quantity).quantize(
        CENT, rounding=ROUND_HALF_UP
    )
