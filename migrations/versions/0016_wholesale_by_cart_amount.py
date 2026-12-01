"""Allow wholesale prices without a per-product quantity minimum."""

from alembic import op

revision = "0016_wholesale_by_cart_amount"
down_revision = "0015_parameter_sequence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_product_brand_wholesale_pair",
        "drr_tproducto_marca",
        type_="check",
    )
    op.create_check_constraint(
        "ck_product_brand_wholesale_pair",
        "drr_tproducto_marca",
        "proma_precio_mayor IS NULL OR proma_precio_mayor >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_product_brand_wholesale_pair",
        "drr_tproducto_marca",
        type_="check",
    )
    op.execute(
        "UPDATE drr_tproducto_marca SET proma_cantidad_min_mayor = "
        "CASE WHEN proma_precio_mayor IS NULL THEN NULL "
        "ELSE COALESCE(proma_cantidad_min_mayor, 2) END "
        "WHERE (proma_precio_mayor IS NULL "
        "AND proma_cantidad_min_mayor IS NOT NULL) "
        "OR (proma_precio_mayor IS NOT NULL "
        "AND proma_cantidad_min_mayor IS NULL)"
    )
    op.create_check_constraint(
        "ck_product_brand_wholesale_pair",
        "drr_tproducto_marca",
        "(proma_precio_mayor IS NULL AND "
        "proma_cantidad_min_mayor IS NULL) OR "
        "(proma_precio_mayor >= 0 AND proma_cantidad_min_mayor >= 2)",
    )
