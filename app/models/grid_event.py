from sqlalchemy import String, DateTime, Text, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
import enum
import datetime


class EventType(str, enum.Enum):
    grid_collapse = "grid_collapse"
    partial_collapse = "partial_collapse"
    frequency_deviation = "frequency_deviation"
    planned_outage = "planned_outage"


class GridEvent(Base):
    """
    Significant grid-level events (collapses, major deviations).
    Populated from NESO incident reports and NERC quarterly summaries.
    """
    __tablename__ = "grid_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[EventType] = mapped_column(SAEnum(EventType))
    started_at: Mapped[datetime.datetime] = mapped_column(DateTime, index=True)
    restored_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(nullable=True)
    description: Mapped[str] = mapped_column(Text)
    source_report: Mapped[str] = mapped_column(String(255))
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        default=datetime.datetime.utcnow
    )
