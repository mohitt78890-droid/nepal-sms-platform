from datetime import datetime
from pathlib import Path
import csv, io
from fastapi import (
    FastAPI, Depends, HTTPException, UploadFile, File, Header,
    BackgroundTasks, WebSocket, WebSocketDisconnect, Request,
)
from fastapi.responses import HTMLResponse, StreamingResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, delete

from .config import settings
from .db import init_db, SessionLocal
from .models import Campaign, Message, Contact, Template
from .providers.factory import get_provider
from .tasks import process_campaign
from .ws import manager
from .auth import check_credentials, is_logged_in

app = FastAPI(title=settings.app_name, version="1.0.0")
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax")


@app.on_event("startup")
async def startup():
    await init_db()


# ---------------------------------------------------------------------------
# Auth
#
# Two independent auth paths share the same /api/v1/* endpoints:
#   1. X-API-Key header  -> for programmatic / integration use.
#   2. Session cookie     -> set after /api/v1/auth/login, used by this
#                             website's own frontend.
# A request is accepted if EITHER is valid, so the same backend serves both
# the dashboard and external API callers without duplicating routes.
# ---------------------------------------------------------------------------
async def auth(request: Request, x_api_key: str | None = Header(default=None)):
    if settings.api_key and x_api_key == settings.api_key:
        return
    if is_logged_in(request):
        return
    raise HTTPException(401, "Not authenticated")


class LoginRequest(BaseModel):
    username: str
    password: str


@app.post("/api/v1/auth/login")
async def login(req: LoginRequest, request: Request):
    if not check_credentials(req.username, req.password):
        raise HTTPException(401, "Invalid username or password")
    request.session["authenticated"] = True
    request.session["username"] = req.username
    return {"ok": True}


@app.post("/api/v1/auth/logout")
async def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/v1/auth/me")
async def me(request: Request):
    if not is_logged_in(request):
        raise HTTPException(401, "Not logged in")
    return {"username": request.session.get("username")}


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if is_logged_in(request):
        return RedirectResponse("/")
    return Path("frontend/login.html").read_text(encoding="utf-8")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    if not is_logged_in(request):
        return RedirectResponse("/login")
    return Path("frontend/index.html").read_text(encoding="utf-8")


@app.get("/health")
async def health():
    return {"ok": True, "mode": settings.sms_mode, "provider": settings.sms_provider}


# ---------------------------------------------------------------------------
# Request/response models
# ---------------------------------------------------------------------------
class SendRequest(BaseModel):
    to: str = Field(min_length=10, max_length=20)
    sender_id: str = Field(min_length=1, max_length=20)
    message: str = Field(min_length=1, max_length=1000)


class CampaignCreate(BaseModel):
    name: str
    sender_id: str
    message: str
    numbers: list[str]


class ContactCreate(BaseModel):
    name: str = ""
    mobile: str = Field(min_length=6, max_length=30)
    tag: str = ""


class TemplateCreate(BaseModel):
    name: str
    body: str = Field(min_length=1, max_length=1000)


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------
@app.get("/api/v1/campaigns", dependencies=[Depends(auth)])
async def campaigns():
    async with SessionLocal() as db:
        rows = (await db.execute(select(Campaign).order_by(Campaign.id.desc()))).scalars().all()
        return [{
            "id": c.id, "name": c.name, "sender_id": c.sender_id,
            "status": c.status, "total": c.total, "queued": c.queued,
            "submitted": c.submitted, "delivered": c.delivered, "failed": c.failed,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        } for c in rows]


@app.post("/api/v1/messages", dependencies=[Depends(auth)])
async def send_one(req: SendRequest):
    provider = get_provider()
    result = await provider.send(req.to, req.message, req.sender_id)
    async with SessionLocal() as db:
        c = Campaign(
            name="Single message", sender_id=req.sender_id, message=req.message,
            total=1, submitted=1 if result["accepted"] else 0,
            delivered=1 if result["status"] == "DELIVERED" else 0,
            failed=0 if result["accepted"] else 1,
            status=result["status"]
        )
        db.add(c)
        await db.flush()
        m = Message(
            campaign_id=c.id, mobile=req.to, text=req.message,
            status=result["status"],
            provider_message_id=result.get("provider_message_id"),
            error=result.get("error"), updated_at=datetime.utcnow()
        )
        db.add(m)
        await db.commit()
        return {"success": result["accepted"], "message_id": m.id, "status": m.status, "error": m.error}


@app.post("/api/v1/campaigns", dependencies=[Depends(auth)])
async def create_campaign(req: CampaignCreate, background_tasks: BackgroundTasks):
    """
    Creates the campaign immediately and returns, then sends every message
    concurrently in the background (bounded by SMS_CONCURRENCY / throttled to
    SMS_RATE_PER_SECOND). Connect to /ws/campaigns/{campaign_id} for
    live per-message progress, or poll GET /api/v1/campaigns/{campaign_id}.
    """
    numbers = [n.strip() for n in req.numbers if n.strip()]
    if not numbers:
        raise HTTPException(400, "numbers list is empty")
    if len(numbers) > 100000:
        raise HTTPException(400, "Maximum 100,000 numbers per campaign")

    async with SessionLocal() as db:
        c = Campaign(
            name=req.name, sender_id=req.sender_id, message=req.message,
            total=len(numbers), queued=len(numbers), status="sending"
        )
        db.add(c)
        await db.commit()
        await db.refresh(c)

    background_tasks.add_task(process_campaign, c.id, req.sender_id, req.message, numbers)
    return {"campaign_id": c.id, "status": "sending", "total": c.total}


@app.get("/api/v1/campaigns/{campaign_id}", dependencies=[Depends(auth)])
async def campaign_status(campaign_id: int):
    async with SessionLocal() as db:
        c = await db.get(Campaign, campaign_id)
        if not c:
            raise HTTPException(404, "Campaign not found")
        return {
            "id": c.id, "name": c.name, "sender_id": c.sender_id,
            "status": c.status, "total": c.total, "queued": c.queued,
            "submitted": c.submitted, "delivered": c.delivered, "failed": c.failed
        }


@app.get("/api/v1/campaigns/{campaign_id}/messages", dependencies=[Depends(auth)])
async def campaign_messages(campaign_id: int):
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(Message).where(Message.campaign_id == campaign_id).order_by(Message.id)
        )).scalars().all()
        return [{
            "id": m.id, "mobile": m.mobile, "status": m.status,
            "provider_message_id": m.provider_message_id, "error": m.error,
        } for m in rows]


@app.get("/api/v1/campaigns/{campaign_id}/report", dependencies=[Depends(auth)])
async def report(campaign_id: int):
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(Message).where(Message.campaign_id == campaign_id)
        )).scalars().all()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["id", "mobile", "status", "provider_message_id", "error", "created_at"])
        for m in rows:
            writer.writerow([m.id, m.mobile, m.status, m.provider_message_id, m.error, m.created_at])
        out.seek(0)
        return StreamingResponse(
            iter([out.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=campaign-{campaign_id}.csv"}
        )


@app.websocket("/ws/campaigns/{campaign_id}")
async def campaign_progress_ws(websocket: WebSocket, campaign_id: int):
    """Live push of per-message send results while a campaign is in flight."""
    await manager.connect(campaign_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(campaign_id, websocket)


@app.post("/api/v1/webhooks/delivery")
async def delivery_webhook(request: Request):
    """
    Optional inbound endpoint for providers that POST delivery receipts.
    Payload shapes vary by provider/account, so this only acts on the fields
    it recognizes (provider_message_id + status) and no-ops otherwise.
    """
    if settings.webhook_secret:
        if request.headers.get("x-webhook-secret") != settings.webhook_secret:
            raise HTTPException(401, "Invalid webhook secret")
    payload = await request.json()
    provider_message_id = str(payload.get("id") or payload.get("provider_message_id") or "")
    status = str(payload.get("status") or "").upper()
    if not provider_message_id or not status:
        return {"ok": False, "reason": "missing id/status"}

    async with SessionLocal() as db:
        rows = (await db.execute(
            select(Message).where(Message.provider_message_id == provider_message_id)
        )).scalars().all()
        for m in rows:
            m.status = status
            m.updated_at = datetime.utcnow()
        await db.commit()
    return {"ok": True, "updated": len(rows)}


# ---------------------------------------------------------------------------
# Contacts
# ---------------------------------------------------------------------------
@app.get("/api/v1/contacts", dependencies=[Depends(auth)])
async def list_contacts(tag: str | None = None):
    async with SessionLocal() as db:
        stmt = select(Contact).order_by(Contact.id.desc())
        if tag:
            stmt = stmt.where(Contact.tag == tag)
        rows = (await db.execute(stmt)).scalars().all()
        return [{"id": c.id, "name": c.name, "mobile": c.mobile, "tag": c.tag} for c in rows]


@app.post("/api/v1/contacts", dependencies=[Depends(auth)])
async def create_contact(req: ContactCreate):
    async with SessionLocal() as db:
        existing = (await db.execute(
            select(Contact).where(Contact.mobile == req.mobile)
        )).scalar_one_or_none()
        if existing:
            raise HTTPException(409, "A contact with this mobile number already exists")
        c = Contact(name=req.name, mobile=req.mobile, tag=req.tag)
        db.add(c)
        await db.commit()
        await db.refresh(c)
        return {"id": c.id, "name": c.name, "mobile": c.mobile, "tag": c.tag}


@app.delete("/api/v1/contacts/{contact_id}", dependencies=[Depends(auth)])
async def delete_contact(contact_id: int):
    async with SessionLocal() as db:
        await db.execute(delete(Contact).where(Contact.id == contact_id))
        await db.commit()
        return {"ok": True}


@app.post("/api/v1/contacts/import", dependencies=[Depends(auth)])
async def import_contacts(file: UploadFile = File(...), tag: str = ""):
    """Parses a CSV (columns: name/mobile or phone/number) and saves new
    contacts, skipping numbers already in the address book."""
    raw = await file.read()
    text = raw.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))

    parsed = []
    for row in rows:
        mobile = (row.get("mobile") or row.get("phone") or row.get("number") or "").strip()
        if not mobile:
            continue
        name = (row.get("name") or "").strip()
        parsed.append((name, mobile))

    added, skipped = 0, 0
    async with SessionLocal() as db:
        existing = set((await db.execute(select(Contact.mobile))).scalars().all())
        for name, mobile in parsed[:100000]:
            if mobile in existing:
                skipped += 1
                continue
            db.add(Contact(name=name, mobile=mobile, tag=tag))
            existing.add(mobile)
            added += 1
        await db.commit()

    return {"parsed": len(parsed), "added": added, "skipped_duplicates": skipped}


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------
@app.get("/api/v1/templates", dependencies=[Depends(auth)])
async def list_templates():
    async with SessionLocal() as db:
        rows = (await db.execute(select(Template).order_by(Template.id.desc()))).scalars().all()
        return [{"id": t.id, "name": t.name, "body": t.body} for t in rows]


@app.post("/api/v1/templates", dependencies=[Depends(auth)])
async def create_template(req: TemplateCreate):
    async with SessionLocal() as db:
        t = Template(name=req.name, body=req.body)
        db.add(t)
        await db.commit()
        await db.refresh(t)
        return {"id": t.id, "name": t.name, "body": t.body}


@app.delete("/api/v1/templates/{template_id}", dependencies=[Depends(auth)])
async def delete_template(template_id: int):
    async with SessionLocal() as db:
        await db.execute(delete(Template).where(Template.id == template_id))
        await db.commit()
        return {"ok": True}
