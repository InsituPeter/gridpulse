from sqlalchemy import Boolean, DateTime, String, Text, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
import datetime
import enum


class EventType(str, enum.Enum):
    grid_collapse = "grid.collapse"
    zone_outage_started = "zone.outage_started"
    zone_power_restored = "zone.power_restored"
    plant_availability_drop = "plant.availability_drop"
    tariff_band_changed = "tariff.band_changed"


class AlertSubscription(Base):
    """
    Webhook subscription. When a matching event fires, GridPulse POSTs
    a JSON payload to webhook_url with a signature header.
    """
    __tablename__ = "alert_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_email: Mapped[str] = mapped_column(String(255), index=True)
    webhook_url: Mapped[str] = mapped_column(String(2048))
    secret: Mapped[str] = mapped_column(String(64))             # HMAC-SHA256 signing secret
    events: Mapped[str] = mapped_column(Text)                   # JSON array of EventType values
    state_filter: Mapped[str | None] = mapped_column(String(60), nullable=True)   # optional
    plant_filter: Mapped[str | None] = mapped_column(String(20), nullable=True)   # neso_code
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    last_triggered_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
