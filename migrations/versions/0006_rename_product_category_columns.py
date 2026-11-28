"""Rename product-category association columns to the DRR naming convention."""

from alembic import op

revision = "0006_rename_product_cat_cols"
down_revision = "0005_rename_category_name"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "drr_tproducto_categoria",
        "product_id",
        new_column_name="procat_tproducto",
    )
    op.alter_column(
        "drr_tproducto_categoria",
        "category_id",
        new_column_name="procat_tcategoria",
    )


def downgrade() -> None:
    op.alter_column(
        "drr_tproducto_categoria",
        "procat_tcategoria",
        new_column_name="category_id",
    )
    op.alter_column(
        "drr_tproducto_categoria",
        "procat_tproducto",
        new_column_name="product_id",
    )
