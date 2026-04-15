from sqlalchemy import String, Enum as SAEnum, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
import enum
import datetime


class KeyTier(str, enum.Enum):
    free = "free"
    pro = "pro"
    enterprise = "enterprise"


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    key_prefix: Mapped[str] = mapped_column(String(8))   # first 8 chars, shown in dashboard
    owner_email: Mapped[str] = mapped_column(String(255), index=True)
    tier: Mapped[KeyTier] = mapped_column(SAEnum(KeyTier), default=KeyTier.free)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, default=datetime.datetime.utcnow
    )
    last_used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
