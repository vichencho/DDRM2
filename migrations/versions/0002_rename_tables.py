"""Rename tables to the DRR naming convention."""

from alembic import op

revision = "0002_rename_tables"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table("categories", "drr_tcategoria")
    op.rename_table("products", "drr_tproducto")
    op.rename_table("product_categories", "drr_tproducto_categoria")
    op.rename_table("admin_users", "drr_tadmin_users")
    op.rename_table("orders", "drr_torder")
    op.rename_table("order_items", "drr_torder_items")

    op.drop_index("ix_categories_slug", table_name="drr_tcategoria")
    op.create_index("ix_drr_tcategoria_slug", "drr_tcategoria", ["slug"], unique=True)
    op.drop_index("ix_products_slug", table_name="drr_tproducto")
    op.create_index("ix_drr_tproducto_slug", "drr_tproducto", ["slug"], unique=True)
    op.drop_index("ix_orders_reference", table_name="drr_torder")
    op.create_index("ix_drr_torder_reference", "drr_torder", ["reference"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_drr_torder_reference", table_name="drr_torder")
    op.create_index("ix_orders_reference", "drr_torder", ["reference"], unique=True)
    op.drop_index("ix_drr_tproducto_slug", table_name="drr_tproducto")
    op.create_index("ix_products_slug", "drr_tproducto", ["slug"], unique=True)
    op.drop_index("ix_drr_tcategoria_slug", table_name="drr_tcategoria")
    op.create_index("ix_categories_slug", "drr_tcategoria", ["slug"], unique=True)

    op.rename_table("drr_torder_items", "order_items")
    op.rename_table("drr_torder", "orders")
    op.rename_table("drr_tadmin_users", "admin_users")
    op.rename_table("drr_tproducto_categoria", "product_categories")
    op.rename_table("drr_tproducto", "products")
    op.rename_table("drr_tcategoria", "categories")
