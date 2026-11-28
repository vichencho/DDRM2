"""Add brands and move product prices and stock to product-brand options."""

from alembic import op
import sqlalchemy as sa

revision = "0008_add_brand_product_pricing"
down_revision = "0007_rename_order_cols"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "drr_tmarca",
        sa.Column("marca_id", sa.Integer(), primary_key=True),
        sa.Column("marca_nombre", sa.String(100), nullable=False, unique=True),
        sa.Column("marca_slug", sa.String(120), nullable=False, unique=True),
        sa.Column("marca_orden", sa.Integer(), nullable=False),
        sa.CheckConstraint("marca_orden >= 0", name="ck_brand_order_nonnegative"),
    )
    marca = sa.table(
        "drr_tmarca",
        sa.column("marca_id", sa.Integer()),
        sa.column("marca_nombre", sa.String()),
        sa.column("marca_slug", sa.String()),
        sa.column("marca_orden", sa.Integer()),
    )
    general_id = op.get_bind().execute(
        sa.insert(marca)
        .values(marca_nombre="General", marca_slug="general", marca_orden=0)
        .returning(marca.c.marca_id)
    ).scalar_one()

    op.create_table(
        "drr_tproducto_marca",
        sa.Column(
            "producto_id",
            sa.Integer(),
            sa.ForeignKey("drr_tproducto.producto_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "marca_id",
            sa.Integer(),
            sa.ForeignKey("drr_tmarca.marca_id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("proma_precio_unitario", sa.Numeric(12, 2), nullable=False),
        sa.Column("proma_precio_mayor", sa.Numeric(12, 2), nullable=True),
        sa.Column("proma_cantidad_min_mayor", sa.Integer(), nullable=True),
        sa.Column("proma_existencia", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "proma_precio_unitario >= 0",
            name="ck_product_brand_retail_price_nonnegative",
        ),
        sa.CheckConstraint(
            "proma_existencia >= 0",
            name="ck_product_brand_stock_nonnegative",
        ),
        sa.CheckConstraint(
            "(proma_precio_mayor IS NULL AND "
            "proma_cantidad_min_mayor IS NULL) OR "
            "(proma_precio_mayor >= 0 AND proma_cantidad_min_mayor >= 2)",
            name="ck_product_brand_wholesale_pair",
        ),
    )
    op.create_index(
        "ix_drr_tproducto_marca_marca_id",
        "drr_tproducto_marca",
        ["marca_id"],
    )
    op.execute(
        sa.text(
            """
            INSERT INTO drr_tproducto_marca
                (producto_id, marca_id, proma_precio_unitario,
                 proma_precio_mayor, proma_cantidad_min_mayor, proma_existencia)
            SELECT producto_id, :marca_id, producto_precio_unitario,
                   producto_precio_mayor, producto_cantidad_min_mayor,
                   producto_existencia
            FROM drr_tproducto
            """
        ).bindparams(marca_id=general_id)
    )

    with op.batch_alter_table("drr_torder_items") as batch:
        batch.add_column(sa.Column("brand_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("brand_name", sa.String(100), nullable=True))
        batch.create_foreign_key(
            "fk_drr_torder_items_brand_id_drr_tmarca",
            "drr_tmarca",
            ["brand_id"],
            ["marca_id"],
            ondelete="RESTRICT",
        )
    op.execute(
        sa.text(
            "UPDATE drr_torder_items SET brand_id = :brand_id, brand_name = 'General'"
        ).bindparams(brand_id=general_id)
    )
    with op.batch_alter_table("drr_torder_items") as batch:
        batch.alter_column(
            "brand_id",
            existing_type=sa.Integer(),
            nullable=False,
        )
        batch.alter_column(
            "brand_name",
            existing_type=sa.String(100),
            nullable=False,
        )

    with op.batch_alter_table("drr_tproducto") as batch:
        batch.drop_constraint("ck_products_retail_price_nonnegative", type_="check")
        batch.drop_constraint("ck_products_stock_nonnegative", type_="check")
        batch.drop_constraint("ck_products_wholesale_pair", type_="check")
        batch.drop_column("producto_precio_unitario")
        batch.drop_column("producto_precio_mayor")
        batch.drop_column("producto_cantidad_min_mayor")
        batch.drop_column("producto_existencia")


def downgrade() -> None:
    with op.batch_alter_table("drr_tproducto") as batch:
        batch.add_column(
            sa.Column(
                "producto_precio_unitario", sa.Numeric(12, 2), nullable=True
            )
        )
        batch.add_column(
            sa.Column("producto_precio_mayor", sa.Numeric(12, 2), nullable=True)
        )
        batch.add_column(
            sa.Column(
                "producto_cantidad_min_mayor", sa.Integer(), nullable=True
            )
        )
        batch.add_column(
            sa.Column("producto_existencia", sa.Integer(), nullable=True)
        )
        batch.create_check_constraint(
            "ck_products_retail_price_nonnegative",
            "producto_precio_unitario >= 0",
        )
        batch.create_check_constraint(
            "ck_products_stock_nonnegative", "producto_existencia >= 0"
        )
        batch.create_check_constraint(
            "ck_products_wholesale_pair",
            "(producto_precio_mayor IS NULL AND "
            "producto_cantidad_min_mayor IS NULL) OR "
            "(producto_precio_mayor >= 0 AND "
            "producto_cantidad_min_mayor >= 2)",
        )

    op.execute(
        sa.text(
            """
            UPDATE drr_tproducto
            SET producto_precio_unitario = (
                    SELECT pb.proma_precio_unitario
                    FROM drr_tproducto_marca AS pb
                    JOIN drr_tmarca AS b ON b.marca_id = pb.marca_id
                    WHERE pb.producto_id = drr_tproducto.producto_id
                    ORDER BY b.marca_orden, b.marca_id
                    LIMIT 1
                ),
                producto_precio_mayor = (
                    SELECT pb.proma_precio_mayor
                    FROM drr_tproducto_marca AS pb
                    JOIN drr_tmarca AS b ON b.marca_id = pb.marca_id
                    WHERE pb.producto_id = drr_tproducto.producto_id
                    ORDER BY b.marca_orden, b.marca_id
                    LIMIT 1
                ),
                producto_cantidad_min_mayor = (
                    SELECT pb.proma_cantidad_min_mayor
                    FROM drr_tproducto_marca AS pb
                    JOIN drr_tmarca AS b ON b.marca_id = pb.marca_id
                    WHERE pb.producto_id = drr_tproducto.producto_id
                    ORDER BY b.marca_orden, b.marca_id
                    LIMIT 1
                ),
                producto_existencia = (
                    SELECT pb.proma_existencia
                    FROM drr_tproducto_marca AS pb
                    JOIN drr_tmarca AS b ON b.marca_id = pb.marca_id
                    WHERE pb.producto_id = drr_tproducto.producto_id
                    ORDER BY b.marca_orden, b.marca_id
                    LIMIT 1
                )
            """
        )
    )

    with op.batch_alter_table("drr_tproducto") as batch:
        batch.alter_column(
            "producto_precio_unitario",
            existing_type=sa.Numeric(12, 2),
            nullable=False,
        )
        batch.alter_column(
            "producto_existencia",
            existing_type=sa.Integer(),
            nullable=False,
        )

    with op.batch_alter_table("drr_torder_items") as batch:
        batch.drop_constraint(
            "fk_drr_torder_items_brand_id_drr_tmarca", type_="foreignkey"
        )
        batch.drop_column("brand_name")
        batch.drop_column("brand_id")

    op.drop_index(
        "ix_drr_tproducto_marca_marca_id",
        table_name="drr_tproducto_marca",
    )
    op.drop_table("drr_tproducto_marca")
    op.drop_table("drr_tmarca")
