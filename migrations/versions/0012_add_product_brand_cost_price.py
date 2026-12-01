"""Add cost price to product-brand options."""

from alembic import op
import sqlalchemy as sa

revision = "0012_cost_price"
down_revision = "0011_add_product_image_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "drr_tproducto_marca",
        sa.Column(
            "proma_precio_costo",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.create_check_constraint(
        "ck_product_brand_cost_price_nonnegative",
        "drr_tproducto_marca",
        "proma_precio_costo >= 0",
    )
    op.create_check_constraint(
        "ck_product_brand_retail_not_below_cost",
        "drr_tproducto_marca",
        "proma_precio_unitario >= proma_precio_costo",
    )
    op.create_check_constraint(
        "ck_product_brand_wholesale_not_below_cost",
        "drr_tproducto_marca",
        "proma_precio_mayor IS NULL OR proma_precio_mayor >= proma_precio_costo",
    )
    op.alter_column(
        "drr_tproducto_marca",
        "proma_precio_costo",
        server_default=None,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_product_brand_wholesale_not_below_cost",
        "drr_tproducto_marca",
        type_="check",
    )
    op.drop_constraint(
        "ck_product_brand_retail_not_below_cost",
        "drr_tproducto_marca",
        type_="check",
    )
    op.drop_constraint(
        "ck_product_brand_cost_price_nonnegative",
        "drr_tproducto_marca",
        type_="check",
    )
    op.drop_column("drr_tproducto_marca", "proma_precio_costo")
