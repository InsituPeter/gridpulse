from sqlalchemy import String, Float, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
import enum


class FuelType(str, enum.Enum):
    gas = "gas"
    hydro = "hydro"
    coal = "coal"
    solar = "solar"
    wind = "wind"
    diesel = "diesel"
    other = "other"


class PlantStatus(str, enum.Enum):
    active = "active"
    decommissioned = "decommissioned"
    under_construction = "under_construction"


class Plant(Base):
    __tablename__ = "plants"

    id: Mapped[int] = mapped_column(primary_key=True)
    neso_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    genco: Mapped[str] = mapped_column(String(120))       # generating company
    state: Mapped[str] = mapped_column(String(60))
    fuel_type: Mapped[FuelType] = mapped_column(SAEnum(FuelType))
    installed_capacity_mw: Mapped[float] = mapped_column(Float)
    status: Mapped[PlantStatus] = mapped_column(
        SAEnum(PlantStatus), default=PlantStatus.active
    )

    availability_records: Mapped[list["PlantAvailability"]] = relationship(
        back_populates="plant"
    )
