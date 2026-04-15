from pydantic import BaseModel, HttpUrl, EmailStr
from app.models.subscription import EventType
import datetime


class SubscribeIn(BaseModel):
    email: EmailStr
    webhook_url: HttpUrl
    events: list[EventType]
    state_filter: str | None = None        # only fire for this state
    plant_filter: str | None = None        # only fire for this neso_code


class SubscriptionOut(BaseModel):
    id: int
    webhook_url: str
    events: list[str]
    state_filter: str | None
    plant_filter: str | None
    is_active: bool
    created_at: datetime.datetime
    last_triggered_at: datetime.datetime | None
    signing_secret: str                    # returned once at creation for HMAC verification
