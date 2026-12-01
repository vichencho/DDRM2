"""Create system parameters table."""

from alembic import op
import sqlalchemy as sa

revision = "0014_system_parameters"
down_revision = "0013_parallel_rate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "drr_tparametro",
        sa.Column("parametro_id", sa.Integer(), primary_key=True),
        sa.Column("parametro_grupo", sa.String(length=10), nullable=False),
        sa.Column("parametro_parametro", sa.String(length=30), nullable=False),
        sa.Column("parametro_valor", sa.String(length=100), nullable=True),
        sa.Column("parametro_tipodato", sa.String(length=12), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "parametro_tipodato IN ('NUMBER', 'STRING', 'DATETIME', 'BOOLEAN')",
            name="ck_system_parameter_data_type",
        ),
    )


def downgrade() -> None:
    op.drop_table("drr_tparametro")
