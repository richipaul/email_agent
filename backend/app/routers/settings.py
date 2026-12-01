from pathlib import Path
from typing import Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from app.database import get_db
from app.models.suppression import SuppressionList
from app.config import settings, BASE_DIR
from app.schemas.settings import SettingsUpdate
from app.integrations.email_provider import email_provider_service

router = APIRouter(prefix="/api/settings", tags=["Settings"])


def _persist_env_updates(updates: Dict[str, str]) -> None:
    """Persists configuration updates into backend/.env so settings survive restarts."""
    if not updates:
        return
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    lines = env_path.read_text(encoding="utf-8").splitlines()
    remaining = dict(updates)
    new_lines: List[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            new_lines.append(f"{key}={remaining.pop(key)}")
        else:
            new_lines.append(line)
    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@router.get("")
async def get_system_settings():
    """Returns application configuration, masking sensitive secrets."""
    return {
        "ollama_base_url": settings.OLLAMA_BASE_URL,
        "ollama_model": settings.OLLAMA_MODEL,
        "safe_test_mode": settings.SAFE_TEST_MODE,
        "auto_reply_enabled": settings.AUTO_REPLY_ENABLED,
        "autopilot_enabled": settings.AUTOPILOT_ENABLED,
        "autopilot_hour": settings.AUTOPILOT_HOUR,
        "default_daily_limit": settings.DEFAULT_DAILY_LIMIT,
        "max_follow_ups_per_lead": settings.MAX_FOLLOW_UPS_PER_LEAD,
        "min_follow_up_days": settings.MIN_FOLLOW_UP_DAYS,
        "require_human_approval": settings.REQUIRE_HUMAN_APPROVAL,
        "email_provider": settings.EMAIL_PROVIDER,
        "smtp_host": settings.SMTP_HOST,
        "smtp_port": settings.SMTP_PORT,
        "smtp_user": settings.SMTP_USER,
        "smtp_from_email": settings.SMTP_FROM_EMAIL,
        "smtp_configured": bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD),
        "search_provider": settings.SEARCH_PROVIDER,
        "resend_configured": bool(settings.RESEND_API_KEY),
        "gmail_configured": bool(settings.GMAIL_CLIENT_ID and settings.GMAIL_CLIENT_SECRET)
    }

@router.put("")
async def update_system_settings(payload: SettingsUpdate):
    """Updates runtime configuration settings and persists them to .env."""
    env_updates: Dict[str, str] = {}

    if payload.ollama_base_url is not None:
        settings.OLLAMA_BASE_URL = payload.ollama_base_url
        env_updates["OLLAMA_BASE_URL"] = payload.ollama_base_url
    if payload.ollama_model is not None:
        settings.OLLAMA_MODEL = payload.ollama_model
        env_updates["OLLAMA_MODEL"] = payload.ollama_model
    if payload.safe_test_mode is not None:
        settings.SAFE_TEST_MODE = payload.safe_test_mode
        env_updates["SAFE_TEST_MODE"] = "true" if payload.safe_test_mode else "false"
    if payload.auto_reply_enabled is not None:
        settings.AUTO_REPLY_ENABLED = payload.auto_reply_enabled
        env_updates["AUTO_REPLY_ENABLED"] = "true" if payload.auto_reply_enabled else "false"
    if payload.autopilot_enabled is not None:
        settings.AUTOPILOT_ENABLED = payload.autopilot_enabled
        env_updates["AUTOPILOT_ENABLED"] = "true" if payload.autopilot_enabled else "false"
    if payload.autopilot_hour is not None:
        settings.AUTOPILOT_HOUR = payload.autopilot_hour
        env_updates["AUTOPILOT_HOUR"] = str(payload.autopilot_hour)
    if payload.default_daily_limit is not None:
        settings.DEFAULT_DAILY_LIMIT = payload.default_daily_limit
        env_updates["DEFAULT_DAILY_LIMIT"] = str(payload.default_daily_limit)
    if payload.max_follow_ups_per_lead is not None:
        settings.MAX_FOLLOW_UPS_PER_LEAD = payload.max_follow_ups_per_lead
        env_updates["MAX_FOLLOW_UPS_PER_LEAD"] = str(payload.max_follow_ups_per_lead)
    if payload.min_follow_up_days is not None:
        settings.MIN_FOLLOW_UP_DAYS = payload.min_follow_up_days
        env_updates["MIN_FOLLOW_UP_DAYS"] = str(payload.min_follow_up_days)
    if payload.email_provider is not None:
        settings.EMAIL_PROVIDER = payload.email_provider
        env_updates["EMAIL_PROVIDER"] = payload.email_provider
    if payload.resend_api_key is not None:
        settings.RESEND_API_KEY = payload.resend_api_key
        env_updates["RESEND_API_KEY"] = payload.resend_api_key
    if payload.smtp_host is not None:
        settings.SMTP_HOST = payload.smtp_host
        env_updates["SMTP_HOST"] = payload.smtp_host
    if payload.smtp_port is not None:
        settings.SMTP_PORT = payload.smtp_port
        env_updates["SMTP_PORT"] = str(payload.smtp_port)
    if payload.smtp_user is not None:
        settings.SMTP_USER = payload.smtp_user
        env_updates["SMTP_USER"] = payload.smtp_user
    if payload.smtp_password is not None and payload.smtp_password.strip() != "":
        settings.SMTP_PASSWORD = payload.smtp_password.strip()
        env_updates["SMTP_PASSWORD"] = settings.SMTP_PASSWORD
    if payload.smtp_from_email is not None:
        settings.SMTP_FROM_EMAIL = payload.smtp_from_email
        env_updates["SMTP_FROM_EMAIL"] = payload.smtp_from_email
    if payload.search_provider is not None:
        settings.SEARCH_PROVIDER = payload.search_provider
        env_updates["SEARCH_PROVIDER"] = payload.search_provider

    _persist_env_updates(env_updates)
    return {"status": "success", "message": "Settings updated successfully"}


class TestSMTPRequest(BaseModel):
    send_test_to: Optional[str] = None


@router.post("/test-smtp")
async def test_smtp_connection(payload: Optional[TestSMTPRequest] = None):
    """Tests SMTP login credentials and optionally sends a live verification email."""
    verify_res = await email_provider_service.verify_smtp_connection()
    if not verify_res.success:
        raise HTTPException(status_code=400, detail=verify_res.error)

    if payload and payload.send_test_to:
        prev_test_mode = settings.SAFE_TEST_MODE
        prev_provider = settings.EMAIL_PROVIDER
        try:
            settings.SAFE_TEST_MODE = False
            if settings.EMAIL_PROVIDER == "test_mode":
                settings.EMAIL_PROVIDER = "smtp"
            send_res = await email_provider_service.send_email(
                to_email=payload.send_test_to.strip(),
                subject="ProspectAI SMTP Verification",
                body=f"This is a verification email from ProspectAI using {settings.SMTP_FROM_EMAIL or settings.SMTP_USER}."
            )
            if not send_res.success:
                raise HTTPException(status_code=400, detail=send_res.error)
            return {
                "status": "success",
                "message": f"SMTP verified and test email sent to {payload.send_test_to.strip()}",
                "message_id": send_res.message_id
            }
        finally:
            settings.SAFE_TEST_MODE = prev_test_mode
            settings.EMAIL_PROVIDER = prev_provider

    return {"status": "success", "message": f"SMTP login verified for {settings.SMTP_USER}"}

@router.get("/suppression")
async def list_suppression_list(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(SuppressionList).order_by(desc(SuppressionList.created_at)))
    return result.scalars().all()

@router.post("/suppression", status_code=status.HTTP_201_CREATED)
async def add_to_suppression(email: str, reason: str = "manual_block", db: AsyncSession = Depends(get_db)):
    clean_email = email.strip().lower()
    existing = (await db.execute(
        select(SuppressionList).where(SuppressionList.email_address == clean_email)
    )).scalar_one_or_none()

    if existing:
        return existing

    record = SuppressionList(email_address=clean_email, reason=reason)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record

@router.delete("/suppression/{email_address}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_from_suppression(email_address: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(SuppressionList).where(SuppressionList.email_address == email_address.strip().lower())
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Email not found in suppression list")

    await db.delete(record)
    await db.commit()
    return None
