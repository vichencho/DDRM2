"""Rename product columns to the DRR naming convention."""

from alembic import op

revision = "0004_rename_product_columns"
down_revision = "0003_rename_category_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("drr_tproducto", "id", new_column_name="producto_id")
    op.alter_column("drr_tproducto", "name", new_column_name="producto_producto")
    op.alter_column("drr_tproducto", "slug", new_column_name="producto_slug")
    op.alter_column(
        "drr_tproducto", "description", new_column_name="producto_descripcion"
    )
    op.alter_column("drr_tproducto", "image_url", new_column_name="producto_imagen_url")
    op.alter_column(
        "drr_tproducto", "retail_price", new_column_name="producto_precio_unitario"
    )
    op.alter_column(
        "drr_tproducto", "wholesale_price", new_column_name="producto_precio_mayor"
    )
    op.alter_column(
        "drr_tproducto",
        "wholesale_min_quantity",
        new_column_name="producto_cantidad_min_mayor",
    )
    op.alter_column("drr_tproducto", "stock", new_column_name="producto_existencia")
    op.alter_column("drr_tproducto", "active", new_column_name="producto_activo")

    op.drop_index("ix_drr_tproducto_slug", table_name="drr_tproducto")
    op.create_index(
        "ix_drr_tproducto_producto_slug",
        "drr_tproducto",
        ["producto_slug"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_drr_tproducto_producto_slug", table_name="drr_tproducto")

    op.alter_column("drr_tproducto", "producto_activo", new_column_name="active")
    op.alter_column("drr_tproducto", "producto_existencia", new_column_name="stock")
    op.alter_column(
        "drr_tproducto",
        "producto_cantidad_min_mayor",
        new_column_name="wholesale_min_quantity",
    )
    op.alter_column(
        "drr_tproducto", "producto_precio_mayor", new_column_name="wholesale_price"
    )
    op.alter_column(
        "drr_tproducto", "producto_precio_unitario", new_column_name="retail_price"
    )
    op.alter_column("drr_tproducto", "producto_imagen_url", new_column_name="image_url")
    op.alter_column(
        "drr_tproducto", "producto_descripcion", new_column_name="description"
    )
    op.alter_column("drr_tproducto", "producto_slug", new_column_name="slug")
    op.alter_column("drr_tproducto", "producto_producto", new_column_name="name")
    op.alter_column("drr_tproducto", "producto_id", new_column_name="id")

    op.create_index("ix_drr_tproducto_slug", "drr_tproducto", ["slug"], unique=True)
