"""Add images for product-brand options."""

from alembic import op
import sqlalchemy as sa

revision = "0017_product_brand_images"
down_revision = "0016_wholesale_by_cart_amount"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "drr_tproducto_marca",
        sa.Column("proma_imagen_url", sa.String(length=2048), nullable=True),
    )
    op.add_column(
        "drr_tproducto_marca",
        sa.Column("proma_imagen_key", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("drr_tproducto_marca", "proma_imagen_key")
    op.drop_column("drr_tproducto_marca", "proma_imagen_url")
