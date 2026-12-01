from typing import List
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from app.database import get_db
from app.models.audit import AgentLog
from app.schemas.agent import AgentStatus, AgentLogResponse, AgentControlRequest
from app.agents.autopilot import autopilot_orchestrator

router = APIRouter(prefix="/api/agents", tags=["Agents"])


@router.post("/autopilot/run")
async def trigger_autopilot_now(db: AsyncSession = Depends(get_db)):
    """Manually triggers the autonomous generate -> rate/approve -> dispatch -> follow-up cycle."""
    return await autopilot_orchestrator.run_daily_cycle(db=db, force=True)

AGENTS_METADATA = [
    {"name": "lead_discovery", "display_name": "Lead Discovery Agent", "role": "Autonomous prospect scraper and business directory searcher"},
    {"name": "company_research", "display_name": "Company Research Agent", "role": "Dossier synthesizer, operational scale & pain point analyst"},
    {"name": "lead_qualification", "display_name": "Lead Qualification Agent", "role": "0-100 rubric scorer and priority categorizer"},
    {"name": "email_generation", "display_name": "Email Generation Agent", "role": "Personalized cold outreach copywriter and hook generator"},
    {"name": "email_outreach", "display_name": "Email Outreach Agent", "role": "Safe dispatcher, rate-limiter, and suppression guardian"},
    {"name": "reply_management", "display_name": "Reply Management Agent", "role": "Contextual intent classifier and reply drafter"},
    {"name": "follow_up", "display_name": "Follow-up Agent", "role": "Interval-based persistent nurturer with strict caps"},
]

@router.get("/status", response_model=List[AgentStatus])
async def get_agents_status(db: AsyncSession = Depends(get_db)):
    """Retrieves operational status, last run, and run counts for all 7 specialized SDR agents."""
    statuses = []

    for meta in AGENTS_METADATA:
        # Get latest log for this agent
        last_log = (await db.execute(
            select(AgentLog)
            .where(AgentLog.agent_name.ilike(f"%{meta['display_name']}%"))
            .order_by(desc(AgentLog.created_at))
            .limit(1)
        )).scalar_one_or_none()

        # Count total runs
        total_runs = (await db.execute(
            select(func.count(AgentLog.id))
            .where(AgentLog.agent_name.ilike(f"%{meta['display_name']}%"))
        )).scalar() or 0

        # Count successes
        success_runs = (await db.execute(
            select(func.count(AgentLog.id))
            .where(
                AgentLog.agent_name.ilike(f"%{meta['display_name']}%"),
                AgentLog.status == "success"
            )
        )).scalar() or 0

        success_rate = round((success_runs / total_runs * 100.0), 1) if total_runs > 0 else 100.0
        current_status = last_log.status if last_log and last_log.status == "running" else "idle"

        statuses.append(AgentStatus(
            name=meta["name"],
            display_name=meta["display_name"],
            role=meta["role"],
            status=current_status,
            last_execution=last_log.created_at if last_log else None,
            current_task=last_log.action if (last_log and last_log.status == "running") else "Awaiting triggers / schedule",
            total_runs=total_runs,
            success_rate=success_rate
        ))

    return statuses

@router.get("/logs", response_model=List[AgentLogResponse])
async def get_agent_logs(
    limit: int = Query(default=100, le=500),
    agent_name: str = Query(default="All"),
    db: AsyncSession = Depends(get_db)
):
    """Retrieves audit trail of all agent actions."""
    query = select(AgentLog).order_by(desc(AgentLog.created_at))
    if agent_name != "All":
        query = query.where(AgentLog.agent_name.ilike(f"%{agent_name}%"))

    result = await db.execute(query.limit(limit))
    return result.scalars().all()

@router.post("/control")
async def control_agent(payload: AgentControlRequest, db: AsyncSession = Depends(get_db)):
    """Allows pausing, resuming, or running an individual agent."""
    db.add(AgentLog(
        agent_name=payload.agent_name,
        action=f"Agent control action: '{payload.action}'",
        status="info",
        details=f"Admin issued {payload.action} signal."
    ))
    await db.commit()
    return {"status": "acknowledged", "agent": payload.agent_name, "action": payload.action}
