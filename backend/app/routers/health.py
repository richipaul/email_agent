from fastapi import APIRouter, Depends
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.database import get_db
from app.config import settings
from app.schemas.settings import SystemHealthResponse, HealthStatus

router = APIRouter(prefix="/api/health", tags=["Health"])

@router.get("", response_model=SystemHealthResponse)
async def check_overall_health(db: AsyncSession = Depends(get_db)):
    # 1. Database Check
    db_health = HealthStatus(status="ok", details="Connected to SQLite with WAL mode")
    try:
        await db.execute(text("SELECT 1"))
    except Exception as e:
        db_health = HealthStatus(status="error", details=str(e))

    # 2. Ollama Check
    ollama_health = HealthStatus(status="warning", details="Ollama daemon is currently unreachable or offline")
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                models = [m.get("name") for m in resp.json().get("models", [])]
                ollama_health = HealthStatus(
                    status="ok",
                    details=f"Ollama online. Available models: {', '.join(models) if models else 'None loaded'}"
                )
    except Exception:
        pass

    # 3. Email Provider Check
    if settings.SAFE_TEST_MODE or settings.EMAIL_PROVIDER == "test_mode":
        email_health = HealthStatus(status="ok", details="Safe Test Mode Active (Emails simulated without sending)")
    elif settings.EMAIL_PROVIDER in ("smtp", "gmail"):
        smtp_ready = bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)
        email_health = HealthStatus(
            status="ok" if smtp_ready else "warning",
            details=f"Live SMTP ({settings.SMTP_USER})" if smtp_ready else "SMTP Password / App Password not set"
        )
    elif settings.EMAIL_PROVIDER == "resend":
        email_health = HealthStatus(
            status="ok" if settings.RESEND_API_KEY else "warning",
            details="Resend configured" if settings.RESEND_API_KEY else "Missing RESEND_API_KEY"
        )
    else:
        email_health = HealthStatus(status="ok", details=f"Provider: {settings.EMAIL_PROVIDER}")

    overall_status = "ok" if db_health.status == "ok" else "error"

    return SystemHealthResponse(
        status=overall_status,
        app_version=settings.VERSION,
        database=db_health,
        ollama=ollama_health,
        email_provider=email_health,
        active_model=settings.OLLAMA_MODEL,
        test_mode=settings.SAFE_TEST_MODE
    )

@router.get("/ollama")
async def check_ollama_detailed():
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "connected",
                    "base_url": settings.OLLAMA_BASE_URL,
                    "target_model": settings.OLLAMA_MODEL,
                    "available_models": data.get("models", [])
                }
    except Exception as e:
        return {
            "status": "offline",
            "base_url": settings.OLLAMA_BASE_URL,
            "target_model": settings.OLLAMA_MODEL,
            "error": str(e),
            "fallback_active": settings.MOCK_LLM_FALLBACK
        }

@router.get("/email")
async def check_email_detailed():
    return {
        "provider": settings.EMAIL_PROVIDER,
        "test_mode": settings.SAFE_TEST_MODE,
        "daily_limit": settings.DEFAULT_DAILY_LIMIT,
        "from_email": settings.SMTP_FROM_EMAIL
    }
