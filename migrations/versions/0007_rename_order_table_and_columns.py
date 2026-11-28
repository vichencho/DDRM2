"""Rename the order table and columns to the DRR naming convention."""

from alembic import op

revision = "0007_rename_order_cols"
down_revision = "0006_rename_product_cat_cols"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_drr_torder_reference", table_name="drr_torder")
    op.rename_table("drr_torder", "drr_torden")

    for old_name, new_name in (
        ("id", "orden_id"),
        ("reference", "orden_reference"),
        ("tracking_token_hash", "orden_tracking_token_hash"),
        ("status", "orden_status"),
        ("customer_name", "orden_customer_name"),
        ("customer_phone", "orden_customer_phone"),
        ("delivery_method", "orden_delivery_method"),
        ("delivery_address", "orden_delivery_address"),
        ("customer_notes", "orden_customer_notes"),
        ("currency", "orden_currency"),
        ("total", "orden_total"),
    ):
        op.alter_column("drr_torden", old_name, new_column_name=new_name)

    op.create_index(
        "ix_drr_torden_orden_reference",
        "drr_torden",
        ["orden_reference"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_drr_torden_orden_reference", table_name="drr_torden")

    for old_name, new_name in (
        ("orden_total", "total"),
        ("orden_currency", "currency"),
        ("orden_customer_notes", "customer_notes"),
        ("orden_delivery_address", "delivery_address"),
        ("orden_delivery_method", "delivery_method"),
        ("orden_customer_phone", "customer_phone"),
        ("orden_customer_name", "customer_name"),
        ("orden_status", "status"),
        ("orden_tracking_token_hash", "tracking_token_hash"),
        ("orden_reference", "reference"),
        ("orden_id", "id"),
    ):
        op.alter_column("drr_torden", old_name, new_column_name=new_name)

    op.rename_table("drr_torden", "drr_torder")
    op.create_index(
        "ix_drr_torder_reference",
        "drr_torder",
        ["reference"],
        unique=True,
    )
