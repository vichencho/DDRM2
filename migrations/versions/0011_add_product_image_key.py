"""Add managed product image keys."""

from alembic import op
import sqlalchemy as sa

revision = "0011_add_product_image_key"
down_revision = "0010_add_exchange_rate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "drr_tproducto",
        sa.Column("producto_imagen_key", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("drr_tproducto", "producto_imagen_key")
