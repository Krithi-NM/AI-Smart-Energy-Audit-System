"""add isolated anomaly test observations

Revision ID: 7e84bc2a91d1
Revises: c0c76f44933b
Create Date: 2026-11-26 15:10:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7e84bc2a91d1"
down_revision: Union[str, None] = "c0c76f44933b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "anomaly_test_observations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("test_run_id", sa.String(length=36), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scenario", sa.String(length=60), nullable=False),
        sa.Column("device_id", sa.String(length=100), nullable=False),
        sa.Column("appliance_id", sa.String(length=120), nullable=False),
        sa.Column("power_w", sa.Float(), nullable=False),
        sa.Column("data_source", sa.String(length=40), nullable=False),
        sa.Column("ground_truth", sa.Boolean(), nullable=False),
        sa.Column("prediction", sa.String(length=20), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("features_json", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_anomaly_test_observations_test_run_id"),
        "anomaly_test_observations",
        ["test_run_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_anomaly_test_observations_test_run_id"),
        table_name="anomaly_test_observations",
    )
    op.drop_table("anomaly_test_observations")
