from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.enums import RiskCategory, ShipmentStatus


class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    shipment_code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    batch_id: Mapped[int] = mapped_column(Integer, ForeignKey("batches.id"), nullable=False, index=True)
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True, index=True)

    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_lat: Mapped[float] = mapped_column(Float, nullable=False)
    source_lng: Mapped[float] = mapped_column(Float, nullable=False)

    dest_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dest_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lng: Mapped[float] = mapped_column(Float, nullable=False)

    vehicle_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    driver_name: Mapped[str | None] = mapped_column(String(150), nullable=True)

    departure_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    original_eta: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_eta: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    planned_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)

    status: Mapped[ShipmentStatus] = mapped_column(
        Enum(ShipmentStatus, name="shipment_status"),
        default=ShipmentStatus.created,
        nullable=False,
        index=True,
    )
    latest_risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    latest_risk_category: Mapped[RiskCategory | None] = mapped_column(
        Enum(RiskCategory, name="risk_category"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
