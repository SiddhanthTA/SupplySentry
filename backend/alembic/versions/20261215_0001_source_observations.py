"""Create source collection and observation tables.

Revision ID: 20261215_0001
Revises:
Create Date: 2026-12-15
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261215_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_key", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("source_key", name="uq_data_sources_source_key"),
    )
    op.create_index("ix_data_sources_source_key", "data_sources", ["source_key"], unique=True)

    op.create_table(
        "collection_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data_source_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_inserted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_unchanged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'partial', 'failed')",
            name="ck_collection_runs_status",
        ),
        sa.CheckConstraint(
            "records_fetched >= 0 AND records_inserted >= 0 "
            "AND records_unchanged >= 0",
            name="ck_collection_runs_nonnegative_counts",
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"], ["data_sources.id"],
            name="fk_collection_runs_data_source_id_data_sources",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_collection_runs_data_source_id", "collection_runs", ["data_source_id"])

    op.create_table(
        "source_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data_source_id", sa.Integer(), nullable=False),
        sa.Column("source_record_id", sa.String(length=200), nullable=True),
        sa.Column("source_reference", sa.String(length=200), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("incident_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("category", sa.String(length=200), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("raw_record", sa.JSON(), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_collection_run_id", sa.Integer(), nullable=True),
        sa.Column("last_collection_run_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["data_source_id"], ["data_sources.id"],
            name="fk_source_observations_data_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["first_collection_run_id"], ["collection_runs.id"],
            name="fk_source_observations_first_collection_run_id_collection_runs",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["last_collection_run_id"], ["collection_runs.id"],
            name="fk_source_observations_last_collection_run_id_collection_runs",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "data_source_id", "payload_sha256",
            name="uq_source_observations_payload",
        ),
        sa.CheckConstraint("seen_count >= 1", name="ck_source_observations_seen_count"),
    )
    op.create_index(
        "ix_source_observations_data_source_id",
        "source_observations",
        ["data_source_id"],
    )
    op.create_index(
        "ix_source_observations_source_record_id",
        "source_observations",
        ["source_record_id"],
    )
    op.create_index(
        "ix_source_observations_source_reference",
        "source_observations",
        ["source_reference"],
    )


def downgrade() -> None:
    op.drop_index("ix_source_observations_source_reference", table_name="source_observations")
    op.drop_index("ix_source_observations_source_record_id", table_name="source_observations")
    op.drop_index("ix_source_observations_data_source_id", table_name="source_observations")
    op.drop_table("source_observations")
    op.drop_index("ix_collection_runs_data_source_id", table_name="collection_runs")
    op.drop_table("collection_runs")
    op.drop_index("ix_data_sources_source_key", table_name="data_sources")
    op.drop_table("data_sources")
