"""Rename the category name column to the DRR naming convention."""

from alembic import op

revision = "0005_rename_category_name"
down_revision = "0004_rename_product_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "drr_tcategoria",
        "categoria_nombre",
        new_column_name="categoria_categoria",
    )


def downgrade() -> None:
    op.alter_column(
        "drr_tcategoria",
        "categoria_categoria",
        new_column_name="categoria_nombre",
    )
