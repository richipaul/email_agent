import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import init_db, AsyncSessionLocal
from app.routers import (
    health,
    products,
    leads,
    campaigns,
    emails,
    conversations,
    analytics,
    agents,
    settings as settings_router
)
from app.models.product import Product
from app.models.lead import Lead
from app.models.campaign import Campaign
from app.models.audit import AgentLog
from sqlalchemy import select

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(name)s - %(message)s"
)
logger = logging.getLogger("prospectai")

async def seed_initial_demo_data():
    """Seeds initial foundational product and verified leads if empty for immediate usability."""
    async with AsyncSessionLocal() as db:
        # Check if product exists
        res = await db.execute(select(Product).limit(1))
        if not res.scalars().first():
            logger.info("Seeding initial product for ProspectAI...")
            default_product = Product(
                product_name="EcoPulse Industrial IoT Monitor",
                description="Real-time multi-facility telemetry sensors and AI anomaly detection for commercial manufacturing plants.",
                value_proposition="Reduces unmetered peak industrial energy surges by up to 22% with zero production downtime.",
                target_industries="Manufacturing, Steel & Metallurgy, Heavy Fabrication, Chemical Processing"
            )
            db.add(default_product)
            await db.commit()
            await db.refresh(default_product)

            # Seed initial sample leads
            sample_leads = [
                Lead(
                    company_name="Bengal Heavy Forgings & Castings Ltd",
                    website="https://bengalforgings.example.com",
                    industry="Steel & Heavy Fabrication",
                    location="Kolkata, West Bengal",
                    company_description="Operates 3 industrial induction furnace facilities producing custom forged railway and automotive components.",
                    business_email="operations@bengalforgings.example.com",
                    contact_name="Debabrata Roy",
                    contact_role="Director of Plant Operations",
                    qualification_score=88.5,
                    qualification_category="high_priority",
                    qualification_reason="Multi-plant induction furnace operator facing steep peak energy tariffs; perfect match for EcoPulse.",
                    research_summary="Operates 3 regional heavy fabrication plants with continuous electrical melt loads.",
                    pain_points='["Severe peak demand penalty charges on quarterly industrial utility bills", "Lack of sub-station telemetry across lines"]',
                    lead_status="qualified"
                ),
                Lead(
                    company_name="Durgapur Precision Tubes Pvt Ltd",
                    website="https://durgapurtubes.example.com",
                    industry="Metal Manufacturing",
                    location="Durgapur, West Bengal",
                    company_description="Manufacturer of seamless carbon steel and boiler grade alloy tubes for thermal power stations.",
                    business_email="purchase@durgapurtubes.example.com",
                    contact_name="Sanjay Banerjee",
                    contact_role="General Manager - Technical Operations",
                    qualification_score=82.0,
                    qualification_category="high_priority",
                    qualification_reason="Continuous extrusion furnaces consume intense megawatt loads; high ROI potential.",
                    research_summary="High volume extrusion mill with automated rolling lines.",
                    pain_points='["Unmonitored motor power factor drops during peak shifts"]',
                    lead_status="qualified"
                ),
                Lead(
                    company_name="Howrah Wire & Rope Machinery Co",
                    website="https://howrahmachinery.example.com",
                    industry="Industrial Machinery",
                    location="Howrah, West Bengal",
                    company_description="OEM builder of wire stranding and industrial haulage machinery.",
                    business_email="contact@howrahmachinery.example.com",
                    contact_name="Anirban Chatterjee",
                    contact_role="Plant Operations Head",
                    qualification_score=64.0,
                    qualification_category="medium_priority",
                    qualification_reason="Medium operational scale; periodic manufacturing batches.",
                    research_summary="Single site fabrication facility with batch-mode machinery testing.",
                    pain_points='["Intermittent testing surges tripping substation breakers"]',
                    lead_status="discovered"
                )
            ]
            db.add_all(sample_leads)

            # Seed default campaign
            default_campaign = Campaign(
                campaign_name="WB Industrial IoT Energy Optimization Q4",
                product_id=default_product.id,
                target_description="Cold outreach to Plant Operations Directors across West Bengal heavy fabrication facilities to introduce EcoPulse monitoring.",
                daily_limit=20,
                campaign_status="approved",
                test_mode=True,
                min_qualification_score=75.0
            )
            db.add(default_campaign)

            db.add(AgentLog(
                agent_name="System Initializer",
                action="Database seeded with initial demonstration product, qualified leads, and Q4 campaign",
                status="success",
                details="Environment ready for immediate workflow execution."
            ))
            await db.commit()
            logger.info("Seeding complete.")

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.integrations.inbox_reader import sync_gmail_inbox
from app.agents.autopilot import autopilot_orchestrator


async def _scheduled_inbox_poll():
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD or settings.SAFE_TEST_MODE:
        return
    try:
        async with AsyncSessionLocal() as db:
            res = await sync_gmail_inbox(db=db, max_messages=25)
            if res.get("processed", 0) > 0:
                logger.info(f"[Inbox Poll] Processed {res['processed']} replies, auto-replied {res['auto_replied']}")
    except Exception as e:
        logger.warning(f"[Inbox Poll] Error: {e}")


async def _scheduled_daily_autopilot():
    if not settings.AUTOPILOT_ENABLED or settings.SAFE_TEST_MODE:
        return
    try:
        from datetime import datetime, timezone
        now_local = datetime.now()
        if now_local.hour < settings.AUTOPILOT_HOUR:
            return
        start_of_local_day_utc = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        async with AsyncSessionLocal() as db:
            ran_today = (await db.execute(
                select(AgentLog).where(
                    AgentLog.agent_name == "Autopilot Orchestrator",
                    AgentLog.status == "success",
                    AgentLog.created_at >= start_of_local_day_utc,
                ).limit(1)
            )).scalars().first()
            if ran_today:
                return
            res = await autopilot_orchestrator.run_daily_cycle(db=db)
            logger.info(f"[Daily Autopilot Catch-up] {res}")
    except Exception as e:
        logger.error(f"[Daily Autopilot] Error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import os
    logger.info("Initializing ProspectAI database...")
    await init_db()
    await seed_initial_demo_data()
    scheduler = None
    if not os.environ.get("VERCEL"):
        scheduler = AsyncIOScheduler()
        scheduler.add_job(_scheduled_inbox_poll, "interval", minutes=2, id="gmail_inbox_poll", replace_existing=True)
        scheduler.add_job(
            _scheduled_daily_autopilot,
            "interval",
            minutes=10,
            next_run_time=None,
            id="daily_autopilot_catchup",
            replace_existing=True,
        )
        from datetime import datetime, timedelta
        scheduler.add_job(
            _scheduled_daily_autopilot,
            "date",
            run_date=datetime.now() + timedelta(seconds=15),
            id="daily_autopilot_startup_check",
        )
        scheduler.start()
        logger.info(f"ProspectAI backend started (Inbox poll: 2m | Autopilot catch-up after {settings.AUTOPILOT_HOUR:02d}:00).")
    yield
    if scheduler:
        scheduler.shutdown(wait=False)
    logger.info("ProspectAI backend shutting down.")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description="Autonomous AI Sales Development Representative (AI SDR) Platform",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global error handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error on {request.method} {request.url}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal Server Error", "detail": str(exc)}
    )

# Mount Routers
app.include_router(health.router)
app.include_router(products.router)
app.include_router(leads.router)
app.include_router(campaigns.router)
app.include_router(emails.router)
app.include_router(conversations.router)
app.include_router(analytics.router)
app.include_router(agents.router)
app.include_router(settings_router.router)

from pathlib import Path
from starlette.staticfiles import StaticFiles
from starlette.responses import FileResponse

STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
@app.get("/leads")
@app.get("/discovery")
@app.get("/campaigns")
@app.get("/inbox")
@app.get("/interested")
@app.get("/monitor")
@app.get("/settings")
async def serve_dashboard():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {
        "app": settings.APP_NAME,
        "version": settings.VERSION,
        "status": "online",
        "docs": "/docs"
    }
