"""Add the parallel USD to VES exchange rate."""

from alembic import op
import sqlalchemy as sa

revision = "0013_parallel_rate"
down_revision = "0012_cost_price"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "drr_ttasa_cambio",
        sa.Column("tasa_usd_ves_paralela", sa.Numeric(16, 6), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE drr_ttasa_cambio "
            "SET tasa_usd_ves_paralela = tasa_usd_ves"
        )
    )
    op.alter_column(
        "drr_ttasa_cambio",
        "tasa_usd_ves_paralela",
        existing_type=sa.Numeric(16, 6),
        nullable=False,
    )
    op.create_check_constraint(
        "ck_exchange_rate_parallel_positive",
        "drr_ttasa_cambio",
        "tasa_usd_ves_paralela > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_exchange_rate_parallel_positive",
        "drr_ttasa_cambio",
        type_="check",
    )
    op.drop_column("drr_ttasa_cambio", "tasa_usd_ves_paralela")
