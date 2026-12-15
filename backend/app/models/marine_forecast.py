from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class MarineForecastSnapshot(Base):
    """One distinct Open-Meteo forecast content version for a requested grid point."""
    __tablename__ = "marine_forecast_snapshots"
    __table_args__ = (UniqueConstraint("data_source_id", "content_sha256", name="uq_marine_snapshot_content"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False, index=True)
    collection_run_id: Mapped[int] = mapped_column(ForeignKey("collection_runs.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requested_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    requested_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    returned_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    returned_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    elevation: Mapped[float | None] = mapped_column(Float)
    timezone: Mapped[str | None] = mapped_column(String(100))
    request_parameters: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    quality: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    seen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    measurements: Mapped[list["MarineForecastMeasurement"]] = relationship(back_populates="snapshot", cascade="all, delete-orphan")


class MarineForecastMeasurement(Base):
    """A single variable value at one valid timestamp in a forecast snapshot."""
    __tablename__ = "marine_forecast_measurements"
    __table_args__ = (UniqueConstraint("snapshot_id", "valid_at", "variable", name="uq_marine_measurement_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("marine_forecast_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    valid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    variable: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    snapshot: Mapped[MarineForecastSnapshot] = relationship(back_populates="measurements")
