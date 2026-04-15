from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text, Enum as SAEnum, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
import datetime
import enum


class DisCo(str, enum.Enum):
    aedc = "AEDC"       # Abuja — FCT, Niger, Kogi, Nasarawa
    bedc = "BEDC"       # Benin — Edo, Delta, Ekiti, Ondo
    ekedc = "EKEDC"     # Eko — Lagos (Eko)
    eedc = "EEDC"       # Enugu — Enugu, Ebonyi, Anambra, Imo, Abia
    ibedc = "IBEDC"     # Ibadan — Oyo, Ogun, Osun, Kwara
    ie = "IE"           # Ikeja — Lagos (Ikeja)
    jedc = "JEDC"       # Jos — Plateau, Benue
    kaedco = "KAEDCO"   # Kaduna — Kaduna, Kebbi, Sokoto, Zamfara
    kedco = "KEDCO"     # Kano — Kano, Katsina, Jigawa
    phedc = "PHEDC"     # Port Harcourt — Rivers, Bayelsa, Cross River, Akwa Ibom
    yedc = "YEDC"       # Yola — Adamawa, Taraba, Gombe, Borno, Yobe


class ServiceBand(str, enum.Enum):
    """
    NERC service bands determine tariff rates.
    Band A = best service (≥20 hrs/day), Band E = worst (<4 hrs/day).
    """
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"


class ZoneUptime(Base):
    """Daily supply hours per state, sourced from DisCo reports and crowd data."""
    __tablename__ = "zone_uptime"
    __table_args__ = (UniqueConstraint("state", "report_date", name="uq_zone_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(String(60), index=True)
    disco: Mapped[DisCo] = mapped_column(SAEnum(DisCo))
    report_date: Mapped[datetime.date] = mapped_column(Date, index=True)
    supply_hours: Mapped[float] = mapped_column(Float)          # hours with power that day
    service_band: Mapped[ServiceBand] = mapped_column(SAEnum(ServiceBand))
    source: Mapped[str] = mapped_column(String(50))             # "nerc_report" | "crowd"
    ingested_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class ZoneReport(Base):
    """Crowd-sourced outage report submitted via POST /v1/zone/report."""
    __tablename__ = "zone_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(String(60), index=True)
    lga: Mapped[str | None] = mapped_column(String(120), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    outage_started_at: Mapped[datetime.datetime] = mapped_column(DateTime, index=True)
    duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)   # null = ongoing
    reporter_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    verified: Mapped[bool] = mapped_column(default=False)       # true once cross-corroborated
