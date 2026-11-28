"""Add the administrator-managed USD to VES exchange rate."""

from decimal import Decimal

from alembic import op
import sqlalchemy as sa

revision = "0010_add_exchange_rate"
down_revision = "0009_rename_brand_name"
branch_labels = None
depends_on = None

INITIAL_RATE = "884.000000"


def upgrade() -> None:
    op.create_table(
        "drr_ttasa_cambio",
        sa.Column("tasa_id", sa.Integer(), primary_key=True),
        sa.Column("tasa_usd_ves", sa.Numeric(16, 6), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("tasa_usd_ves > 0", name="ck_exchange_rate_positive"),
    )
    op.execute(
        sa.text(
            "INSERT INTO drr_ttasa_cambio (tasa_id, tasa_usd_ves) "
            "VALUES (1, :rate)"
        ).bindparams(
            sa.bindparam(
                "rate",
                value=Decimal(INITIAL_RATE),
                type_=sa.Numeric(16, 6),
            )
        )
    )
    op.add_column(
        "drr_torden",
        sa.Column(
            "orden_exchange_rate",
            sa.Numeric(16, 6),
            nullable=False,
            server_default=sa.text(INITIAL_RATE),
        ),
    )
    op.create_check_constraint(
        "ck_orders_exchange_rate_positive",
        "drr_torden",
        "orden_exchange_rate > 0",
    )
    op.alter_column("drr_torden", "orden_exchange_rate", server_default=None)


def downgrade() -> None:
    op.drop_constraint(
        "ck_orders_exchange_rate_positive", "drr_torden", type_="check"
    )
    op.drop_column("drr_torden", "orden_exchange_rate")
    op.drop_table("drr_ttasa_cambio")
