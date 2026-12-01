"""Add parameter sequence and group-scoped uniqueness."""

from alembic import op
import sqlalchemy as sa

revision = "0015_parameter_sequence"
down_revision = "0014_system_parameters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "drr_tparametro",
        sa.Column("parametro_secuencia", sa.Integer(), nullable=True),
    )
    op.execute(
        sa.text(
            """
            WITH parameter_order AS (
                SELECT
                    parametro_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY parametro_grupo
                        ORDER BY parametro_parametro, parametro_id
                    ) AS sequence_number
                FROM drr_tparametro
            )
            UPDATE drr_tparametro
            SET parametro_secuencia = parameter_order.sequence_number
            FROM parameter_order
            WHERE drr_tparametro.parametro_id = parameter_order.parametro_id
            """
        )
    )
    op.alter_column(
        "drr_tparametro",
        "parametro_secuencia",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_system_parameter_group_sequence",
        "drr_tparametro",
        ["parametro_grupo", "parametro_secuencia"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_system_parameter_group_sequence",
        "drr_tparametro",
        type_="unique",
    )
    op.drop_column("drr_tparametro", "parametro_secuencia")
