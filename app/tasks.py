import asyncio
from datetime import datetime

from .config import settings
from .db import SessionLocal
from .models import Campaign, Message
from .providers.factory import get_provider
from .ws import manager


async def process_campaign(campaign_id: int, sender_id: str, message: str, numbers: list[str]):
    """
    Sends every number concurrently, bounded by SMS_CONCURRENCY workers and
    throttled to SMS_RATE_PER_SECOND overall, so this respects provider rate
    limits instead of hammering the API. Each result is written to the DB and
    broadcast over the campaign's websocket the instant it completes.
    """
    provider = get_provider()
    sem = asyncio.Semaphore(max(1, settings.sms_concurrency))
    min_interval = (1.0 / settings.sms_rate_per_second) if settings.sms_rate_per_second > 0 else 0
    lock = asyncio.Lock()
    last_send = {"t": 0.0}

    async def throttle():
        if min_interval <= 0:
            return
        async with lock:
            loop = asyncio.get_event_loop()
            now = loop.time()
            wait = last_send["t"] + min_interval - now
            if wait > 0:
                await asyncio.sleep(wait)
            last_send["t"] = loop.time()

    async def send_one(number: str):
        async with sem:
            await throttle()
            try:
                result = await provider.send(number, message, sender_id)
            except Exception as exc:
                result = {"accepted": False, "provider_message_id": None,
                          "status": "FAILED", "error": str(exc)}

            async with SessionLocal() as db:
                status = result["status"]
                db.add(Message(
                    campaign_id=campaign_id, mobile=number, text=message,
                    status=status,
                    provider_message_id=result.get("provider_message_id"),
                    error=result.get("error"), updated_at=datetime.utcnow(),
                ))
                c = await db.get(Campaign, campaign_id)
                c.queued = max(0, c.queued - 1)
                if status == "SUBMITTED":
                    c.submitted += 1
                elif status == "DELIVERED":
                    c.delivered += 1
                elif status == "FAILED":
                    c.failed += 1
                await db.commit()

                await manager.broadcast(campaign_id, {
                    "type": "message", "mobile": number, "status": status,
                    "error": result.get("error"),
                    "queued": c.queued, "submitted": c.submitted,
                    "delivered": c.delivered, "failed": c.failed, "total": c.total,
                })

    await asyncio.gather(*(send_one(n) for n in numbers))

    async with SessionLocal() as db:
        c = await db.get(Campaign, campaign_id)
        c.status = "completed"
        await db.commit()
        await manager.broadcast(campaign_id, {"type": "complete", "campaign_id": campaign_id})
