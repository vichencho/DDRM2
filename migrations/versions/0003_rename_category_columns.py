"""Rename category columns to the DRR naming convention."""

from alembic import op

revision = "0003_rename_category_columns"
down_revision = "0002_rename_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("drr_tcategoria", "id", new_column_name="categoria_id")
    op.alter_column("drr_tcategoria", "name", new_column_name="categoria_nombre")
    op.alter_column("drr_tcategoria", "slug", new_column_name="categoria_slug")
    op.alter_column("drr_tcategoria", "sort_order", new_column_name="categoria_orden")

    op.drop_index("ix_drr_tcategoria_slug", table_name="drr_tcategoria")
    op.create_index(
        "ix_drr_tcategoria_categoria_slug",
        "drr_tcategoria",
        ["categoria_slug"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_drr_tcategoria_categoria_slug", table_name="drr_tcategoria")

    op.alter_column("drr_tcategoria", "categoria_orden", new_column_name="sort_order")
    op.alter_column("drr_tcategoria", "categoria_slug", new_column_name="slug")
    op.alter_column("drr_tcategoria", "categoria_nombre", new_column_name="name")
    op.alter_column("drr_tcategoria", "categoria_id", new_column_name="id")

    op.create_index("ix_drr_tcategoria_slug", "drr_tcategoria", ["slug"], unique=True)
