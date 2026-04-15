import hashlib
import secrets
from datetime import datetime

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.api_key import ApiKey, KeyTier

API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=True)


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


def generate_api_key() -> tuple[str, str]:
    """Returns (raw_key, key_hash). Store only the hash."""
    raw = "gp_" + secrets.token_urlsafe(32)
    return raw, _hash_key(raw)


async def get_current_key(
    raw_key: str = Security(API_KEY_HEADER),
    db: AsyncSession = Depends(get_db),
) -> ApiKey:
    key_hash = _hash_key(raw_key)
    result = await db.execute(
        select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active == True)
    )
    api_key = result.scalar_one_or_none()

    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    # update last_used_at without blocking the request path
    await db.execute(
        update(ApiKey)
        .where(ApiKey.id == api_key.id)
        .values(last_used_at=datetime.utcnow())
    )
    await db.commit()
    return api_key


def require_tier(*allowed_tiers: KeyTier):
    """Dependency factory: enforces minimum key tier."""
    async def _check(api_key: ApiKey = Depends(get_current_key)) -> ApiKey:
        if api_key.tier not in allowed_tiers:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This endpoint requires one of: {[t.value for t in allowed_tiers]}",
            )
        return api_key
    return _check
