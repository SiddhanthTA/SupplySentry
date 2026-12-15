"""Add versioned marine forecast snapshots and hourly measurements.

Revision ID: 20261215_0002
Revises: 20261215_0001
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "20261215_0002"
down_revision: Union[str, None] = "20261215_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table("marine_forecast_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data_source_id", sa.Integer(), nullable=False),
        sa.Column("collection_run_id", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_latitude", sa.Float(), nullable=False),
        sa.Column("requested_longitude", sa.Float(), nullable=False),
        sa.Column("returned_latitude", sa.Float(), nullable=False),
        sa.Column("returned_longitude", sa.Float(), nullable=False),
        sa.Column("elevation", sa.Float(), nullable=True),
        sa.Column("timezone", sa.String(100), nullable=True),
        sa.Column("request_parameters", sa.JSON(), nullable=False),
        sa.Column("source_metadata", sa.JSON(), nullable=False),
        sa.Column("quality", sa.JSON(), nullable=False),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_count", sa.Integer(), nullable=False, server_default="1"),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collection_run_id"], ["collection_runs.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("data_source_id", "content_sha256", name="uq_marine_snapshot_content"),
        sa.CheckConstraint("seen_count >= 1", name="ck_marine_snapshot_seen_count"))
    op.create_index("ix_marine_forecast_snapshots_data_source_id", "marine_forecast_snapshots", ["data_source_id"])
    op.create_index("ix_marine_forecast_snapshots_collection_run_id", "marine_forecast_snapshots", ["collection_run_id"])
    op.create_table("marine_forecast_measurements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_id", sa.Integer(), nullable=False),
        sa.Column("valid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("variable", sa.String(100), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(50), nullable=False),
        sa.ForeignKeyConstraint(["snapshot_id"], ["marine_forecast_snapshots.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("snapshot_id", "valid_at", "variable", name="uq_marine_measurement_key"))
    op.create_index("ix_marine_forecast_measurements_snapshot_id", "marine_forecast_measurements", ["snapshot_id"])
    op.create_index("ix_marine_forecast_measurements_valid_at", "marine_forecast_measurements", ["valid_at"])


def downgrade() -> None:
    op.drop_index("ix_marine_forecast_measurements_valid_at", table_name="marine_forecast_measurements")
    op.drop_index("ix_marine_forecast_measurements_snapshot_id", table_name="marine_forecast_measurements")
    op.drop_table("marine_forecast_measurements")
    op.drop_index("ix_marine_forecast_snapshots_collection_run_id", table_name="marine_forecast_snapshots")
    op.drop_index("ix_marine_forecast_snapshots_data_source_id", table_name="marine_forecast_snapshots")
    op.drop_table("marine_forecast_snapshots")
