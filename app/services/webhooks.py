"""
Webhook dispatcher.
Called as a FastAPI BackgroundTask — fire and forget, with up to 3 retries.
Outbound POST includes an X-GridPulse-Signature header (HMAC-SHA256 of the JSON body)
so consumers can verify authenticity.
"""

import hashlib
import hmac
import json
import structlog
import httpx
from sqlalchemy import select, update

from app.database import AsyncSessionLocal
from app.models.subscription import AlertSubscription, EventType
import datetime

log = structlog.get_logger(__name__)
_MAX_RETRIES = 3
_TIMEOUT = 10.0


def _sign(payload: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


async def dispatch_event(
    event_type: EventType,
    payload: dict,
    state_filter: str | None = None,
    plant_filter: str | None = None,
) -> None:
    """
    Find all active subscriptions matching the event + optional filters and POST to each.
    Runs inside a background task — exceptions are logged, not re-raised.
    """
    async with AsyncSessionLocal() as db:
        q = select(AlertSubscription).where(AlertSubscription.is_active == True)
        result = await db.execute(q)
        subscriptions = result.scalars().all()

    body = {"event": event_type.value, "data": payload,
            "fired_at": datetime.datetime.utcnow().isoformat()}
    body_bytes = json.dumps(body, default=str).encode()

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        for sub in subscriptions:
            subscribed_events = json.loads(sub.events)
            if event_type.value not in subscribed_events:
                continue
            if sub.state_filter and state_filter and sub.state_filter.lower() != state_filter.lower():
                continue
            if sub.plant_filter and plant_filter and sub.plant_filter != plant_filter:
                continue

            signature = _sign(body_bytes, sub.secret)
            await _post_with_retry(client, sub, body_bytes, signature)


async def _post_with_retry(
    client: httpx.AsyncClient,
    sub: AlertSubscription,
    body: bytes,
    signature: str,
) -> None:
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            resp = await client.post(
                sub.webhook_url,
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-GridPulse-Signature": signature,
                    "X-GridPulse-Subscription-Id": str(sub.id),
                },
            )
            if resp.status_code < 300:
                async with AsyncSessionLocal() as db:
                    await db.execute(
                        update(AlertSubscription)
                        .where(AlertSubscription.id == sub.id)
                        .values(last_triggered_at=datetime.datetime.utcnow())
                    )
                    await db.commit()
                log.info("webhook.delivered", sub_id=sub.id, attempt=attempt)
                return
            log.warning("webhook.bad_status", sub_id=sub.id, status=resp.status_code, attempt=attempt)
        except Exception as exc:
            log.warning("webhook.error", sub_id=sub.id, error=str(exc), attempt=attempt)
    log.error("webhook.failed_all_retries", sub_id=sub.id)
