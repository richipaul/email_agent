from typing import List, Dict, Any, Optional
from pydantic import BaseModel

class OverviewMetrics(BaseModel):
    total_leads: int
    qualified_leads: int
    emails_sent: int
    emails_delivered: int
    replies_received: int
    positive_responses: int
    negative_responses: int
    meetings_requested: int
    opt_outs: int
    bounce_rate: float
    reply_rate: float
    positive_response_rate: float
    meeting_conversion_rate: float

class FunnelStage(BaseModel):
    stage: str
    count: int
    percentage: float

class ActivityItem(BaseModel):
    id: int
    timestamp: str
    type: str # lead_discovered | email_sent | reply_received | meeting_requested | opt_out
    title: str
    description: str

class CampaignPerformancePoint(BaseModel):
    date: str
    sent: int
    delivered: int
    replied: int
    positive: int

class AnalyticsOverviewResponse(BaseModel):
    metrics: OverviewMetrics
    funnel: List[FunnelStage]
    chart_data: List[CampaignPerformancePoint]
    recent_activity: List[ActivityItem]
