from sqlalchemy import Date, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
import datetime


class PlantAvailability(Base):
    """
    One row per plant per day.
    PAF = available_capacity_mw / installed_capacity_mw * 100
    Source is the NESO/NERC report slug stored in S3.
    """
    __tablename__ = "plant_availability"
    __table_args__ = (
        UniqueConstraint("plant_id", "report_date", name="uq_plant_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plant_id: Mapped[int] = mapped_column(ForeignKey("plants.id"), index=True)
    report_date: Mapped[datetime.date] = mapped_column(Date, index=True)

    installed_capacity_mw: Mapped[float] = mapped_column(Float)
    available_capacity_mw: Mapped[float] = mapped_column(Float)
    paf_percent: Mapped[float] = mapped_column(Float)       # derived, stored for query speed

    # audit
    source_report: Mapped[str] = mapped_column(String(255))  # S3 key of the source PDF
    ingested_at: Mapped[datetime.datetime] = mapped_column(
        default=datetime.datetime.utcnow
    )

    plant: Mapped["Plant"] = relationship(back_populates="availability_records")
