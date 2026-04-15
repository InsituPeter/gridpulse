from sqlalchemy import Date, Float, String, Enum as SAEnum, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.zone import DisCo, ServiceBand
import datetime


class TariffRate(Base):
    """
    NERC-approved tariff rates per DisCo per band, effective from a given date.
    Query the latest effective_from ≤ today for the current rate.
    Rates are in ₦ per kWh.
    """
    __tablename__ = "tariff_rates"
    __table_args__ = (
        UniqueConstraint("disco", "band", "effective_from", name="uq_tariff_rate"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    disco: Mapped[DisCo] = mapped_column(SAEnum(DisCo), index=True)
    band: Mapped[ServiceBand] = mapped_column(SAEnum(ServiceBand))
    rate_naira_per_kwh: Mapped[float] = mapped_column(Float)
    effective_from: Mapped[datetime.date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(255))            # NERC order reference
