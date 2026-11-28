"""Rename the brand name column to the DRR naming convention."""

from alembic import op

revision = "0009_rename_brand_name"
down_revision = "0008_add_brand_product_pricing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("drr_tmarca", "marca_nombre", new_column_name="marca_marca")


def downgrade() -> None:
    op.alter_column("drr_tmarca", "marca_marca", new_column_name="marca_nombre")
