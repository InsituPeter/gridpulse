from sqlalchemy import DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
import datetime


class GridStatus(Base):
    """
    Point-in-time snapshot of national grid performance.
    Populated by the NESO scraper after each daily report ingest.
    One row per report date — query the latest for current status.
    """
    __tablename__ = "grid_status"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_date: Mapped[datetime.date] = mapped_column(unique=True, index=True)

    total_installed_mw: Mapped[float] = mapped_column(Float)
    total_available_mw: Mapped[float] = mapped_column(Float)   # sum of plant available caps
    total_dispatched_mw: Mapped[float] = mapped_column(Float)  # actual generation dispatched
    system_frequency_hz: Mapped[float | None] = mapped_column(Float, nullable=True)  # 50 Hz nominal
    grid_paf_percent: Mapped[float] = mapped_column(Float)     # system-wide PAF

    source_report: Mapped[str] = mapped_column(String(255))
    ingested_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
