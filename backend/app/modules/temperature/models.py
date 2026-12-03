from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.enums import ExcursionType, ReadingFlag


class IngestionBatch(Base):
    __tablename__ = "ingestion_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    shipment_id: Mapped[int] = mapped_column(Integer, ForeignKey("shipments.id"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accepted_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    submitted_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True, index=True)


class TemperatureLog(Base):
    __tablename__ = "temperature_logs"
    __table_args__ = (
        UniqueConstraint("shipment_id", "recorded_at", name="uq_temperature_logs_shipment_recorded"),
        Index("ix_temperature_logs_shipment_recorded", "shipment_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    shipment_id: Mapped[int] = mapped_column(Integer, ForeignKey("shipments.id"), nullable=False, index=True)
    ingestion_batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ingestion_batches.id"), nullable=False, index=True
    )
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    humidity_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    flag: Mapped[ReadingFlag] = mapped_column(
        Enum(ReadingFlag, name="reading_flag"), default=ReadingFlag.ok, nullable=False, index=True
    )
    flag_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(100), nullable=True)


class Excursion(Base):
    __tablename__ = "excursions"
    __table_args__ = (
        UniqueConstraint("shipment_id", "type", "started_at", name="uq_excursions_shipment_type_started"),
        CheckConstraint("severity IN ('heat', 'cold', 'freeze')", name="ck_excursions_severity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    shipment_id: Mapped[int] = mapped_column(Integer, ForeignKey("shipments.id"), nullable=False, index=True)
    type: Mapped[ExcursionType] = mapped_column(Enum(ExcursionType, name="excursion_type"), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_uncertain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    peak_temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    deviation_c: Mapped[float] = mapped_column(Float, nullable=False)
    reading_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    contains_suspect_readings: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
