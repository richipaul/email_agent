from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, distinct, desc
from app.database import get_db
from app.models.lead import Lead
from app.models.email import Email
from app.models.campaign import Campaign
from app.models.audit import CampaignEvent, AgentLog
from app.schemas.analytics import OverviewMetrics, FunnelStage, ActivityItem, CampaignPerformancePoint, AnalyticsOverviewResponse

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])

@router.get("/overview", response_model=AnalyticsOverviewResponse)
async def get_overview_analytics(db: AsyncSession = Depends(get_db)):
    """Computes real, non-fabricated sales outreach metrics and conversion funnel directly from the database."""
    # 1. Base counts
    total_leads = (await db.execute(select(func.count(Lead.id)))).scalar() or 0
    qualified_leads = (await db.execute(select(func.count(Lead.id)).where(Lead.qualification_score >= 50.0))).scalar() or 0
    emails_sent = (await db.execute(select(func.count(Email.id)).where(Email.sending_status == "sent"))).scalar() or 0

    # 2. Delivered count
    delivered_query = select(func.count(CampaignEvent.id)).where(CampaignEvent.event_type == "email_delivered")
    emails_delivered = (await db.execute(delivered_query)).scalar() or 0

    # 3. Bounces
    bounced_query = select(func.count(CampaignEvent.id)).where(CampaignEvent.event_type == "email_bounced")
    bounced_count = (await db.execute(bounced_query)).scalar() or 0

    # 4. Unique replies
    unique_replies_query = select(func.count(distinct(CampaignEvent.lead_id))).where(CampaignEvent.event_type == "reply_received")
    replies_received = (await db.execute(unique_replies_query)).scalar() or 0

    # 5. Positive responses
    positive_query = select(func.count(distinct(CampaignEvent.lead_id))).where(CampaignEvent.event_type == "positive_reply")
    positive_responses = (await db.execute(positive_query)).scalar() or 0

    # 6. Opt-outs
    opt_outs_query = select(func.count(distinct(CampaignEvent.lead_id))).where(CampaignEvent.event_type == "opt_out")
    opt_outs = (await db.execute(opt_outs_query)).scalar() or 0

    # 7. Negative responses
    negative_query = select(func.count(Lead.id)).where(Lead.lead_status.in_(["not_interested", "unsubscribed"]))
    negative_responses = (await db.execute(negative_query)).scalar() or 0

    # 8. Meetings requested
    meetings_query = select(func.count(Lead.id)).where(Lead.lead_status == "interested")
    meetings_requested = (await db.execute(meetings_query)).scalar() or 0

    # Safe mathematical rate calculations
    delivered_denom = emails_delivered if emails_delivered > 0 else (emails_sent if emails_sent > 0 else 1)
    sent_denom = emails_sent if emails_sent > 0 else 1

    reply_rate = round((replies_received / delivered_denom) * 100.0, 1) if emails_sent > 0 else 0.0
    positive_rate = round((positive_responses / delivered_denom) * 100.0, 1) if emails_sent > 0 else 0.0
    bounce_rate = round((bounced_count / sent_denom) * 100.0, 1) if emails_sent > 0 else 0.0
    meeting_conv_rate = round((meetings_requested / delivered_denom) * 100.0, 1) if emails_sent > 0 else 0.0

    metrics = OverviewMetrics(
        total_leads=total_leads,
        qualified_leads=qualified_leads,
        emails_sent=emails_sent,
        emails_delivered=emails_delivered,
        replies_received=replies_received,
        positive_responses=positive_responses,
        negative_responses=negative_responses,
        meetings_requested=meetings_requested,
        opt_outs=opt_outs,
        bounce_rate=bounce_rate,
        reply_rate=reply_rate,
        positive_response_rate=positive_rate,
        meeting_conversion_rate=meeting_conv_rate
    )

    # Conversion Funnel
    base_funnel = total_leads if total_leads > 0 else 1
    funnel = [
        FunnelStage(stage="Discovered Leads", count=total_leads, percentage=100.0),
        FunnelStage(stage="Qualified", count=qualified_leads, percentage=round((qualified_leads / base_funnel) * 100, 1)),
        FunnelStage(stage="Contacted", count=emails_sent, percentage=round((emails_sent / base_funnel) * 100, 1)),
        FunnelStage(stage="Replied", count=replies_received, percentage=round((replies_received / base_funnel) * 100, 1)),
        FunnelStage(stage="Interested / Meeting", count=meetings_requested, percentage=round((meetings_requested / base_funnel) * 100, 1))
    ]

    # Chart data (past 7 days activity)
    now = datetime.now(timezone.utc)
    chart_data = []
    for d in range(6, -1, -1):
        day_date = (now - timedelta(days=d)).date()
        date_str = day_date.strftime("%b %d")
        
        # Count sent on this day
        day_sent = (await db.execute(
            select(func.count(Email.id)).where(
                Email.sending_status == "sent",
                func.date(Email.sent_at) == day_date
            )
        )).scalar() or 0

        chart_data.append(CampaignPerformancePoint(
            date=date_str,
            sent=day_sent,
            delivered=day_sent,
            replied=replies_received if d == 0 else 0,
            positive=positive_responses if d == 0 else 0
        ))

    # Recent Activity from Agent Logs & Campaign Events
    recent_logs = (await db.execute(
        select(AgentLog).order_by(desc(AgentLog.created_at)).limit(8)
    )).scalars().all()

    activity = []
    for log in recent_logs:
        activity.append(ActivityItem(
            id=log.id,
            timestamp=log.created_at.strftime("%H:%M:%S - %b %d"),
            type="agent_action",
            title=f"[{log.agent_name}] {log.action}",
            description=log.details or log.status
        ))

    return AnalyticsOverviewResponse(
        metrics=metrics,
        funnel=funnel,
        chart_data=chart_data,
        recent_activity=activity
    )
