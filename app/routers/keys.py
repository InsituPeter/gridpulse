from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
import datetime

from app.auth.api_keys import generate_api_key
from app.database import get_db
from app.models.api_key import ApiKey, KeyTier

router = APIRouter(prefix="/keys", tags=["API Keys"])


class KeyRequest(BaseModel):
    email: EmailStr
    tier: KeyTier = KeyTier.free


class KeyResponse(BaseModel):
    key: str          # shown ONCE — consumer must store it
    prefix: str
    tier: KeyTier
    message: str


@router.post("", response_model=KeyResponse, status_code=status.HTTP_201_CREATED)
async def issue_api_key(
    body: KeyRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Issue a new API key. The raw key is returned exactly once — it cannot be retrieved again.
    Store it immediately. Enterprise tier keys require manual approval; contact support.
    """
    if body.tier == KeyTier.enterprise:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Enterprise keys are issued manually. Email support@gridpulse.ng.",
        )

    raw_key, key_hash = generate_api_key()
    prefix = raw_key[:10]

    api_key = ApiKey(
        key_hash=key_hash,
        key_prefix=prefix,
        owner_email=body.email,
        tier=body.tier,
        created_at=datetime.datetime.utcnow(),
    )
    db.add(api_key)
    await db.commit()

    return KeyResponse(
        key=raw_key,
        prefix=prefix,
        tier=body.tier,
        message="Store this key securely — it will not be shown again.",
    )
