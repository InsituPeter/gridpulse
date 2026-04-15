import json
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
import datetime

from app.auth.api_keys import get_current_key
from app.database import get_db
from app.models.api_key import ApiKey
from app.models.subscription import AlertSubscription
from app.schemas.alerts import SubscribeIn, SubscriptionOut

router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.post("/subscribe", response_model=SubscriptionOut, status_code=status.HTTP_201_CREATED)
async def subscribe(
    body: SubscribeIn,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Register a webhook to receive event notifications.
    The `signing_secret` is returned once — use it to verify
    `X-GridPulse-Signature` headers on incoming payloads (HMAC-SHA256).

    Supported events:
    - `grid.collapse`
    - `zone.outage_started`
    - `zone.power_restored`
    - `plant.availability_drop`
    - `tariff.band_changed`
    """
    secret = secrets.token_hex(32)
    sub = AlertSubscription(
        owner_email=body.email,
        webhook_url=str(body.webhook_url),
        secret=secret,
        events=json.dumps([e.value for e in body.events]),
        state_filter=body.state_filter,
        plant_filter=body.plant_filter,
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)

    return SubscriptionOut(
        id=sub.id,
        webhook_url=sub.webhook_url,
        events=json.loads(sub.events),
        state_filter=sub.state_filter,
        plant_filter=sub.plant_filter,
        is_active=sub.is_active,
        created_at=sub.created_at,
        last_triggered_at=sub.last_triggered_at,
        signing_secret=secret,
    )


@router.get("/subscriptions", response_model=list[SubscriptionOut])
async def list_subscriptions(
    db: AsyncSession = Depends(get_db),
    current_key: ApiKey = Depends(get_current_key),
):
    """List all active webhook subscriptions for the authenticated account."""
    result = await db.execute(
        select(AlertSubscription)
        .where(AlertSubscription.owner_email == current_key.owner_email,
               AlertSubscription.is_active == True)
    )
    subs = result.scalars().all()
    return [
        SubscriptionOut(
            id=s.id,
            webhook_url=s.webhook_url,
            events=json.loads(s.events),
            state_filter=s.state_filter,
            plant_filter=s.plant_filter,
            is_active=s.is_active,
            created_at=s.created_at,
            last_triggered_at=s.last_triggered_at,
            signing_secret="[hidden]",   # never re-expose after creation
        )
        for s in subs
    ]


@router.delete("/subscriptions/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription(
    subscription_id: int,
    db: AsyncSession = Depends(get_db),
    current_key: ApiKey = Depends(get_current_key),
):
    """Deactivate a webhook subscription. Does not delete the row (preserves audit trail)."""
    result = await db.execute(
        select(AlertSubscription).where(
            AlertSubscription.id == subscription_id,
            AlertSubscription.owner_email == current_key.owner_email,
        )
    )
    sub = result.scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Subscription not found or does not belong to this account.")
    await db.execute(
        update(AlertSubscription)
        .where(AlertSubscription.id == subscription_id)
        .values(is_active=False, last_triggered_at=datetime.datetime.utcnow())
    )
    await db.commit()
