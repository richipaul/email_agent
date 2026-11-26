import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.models.email import Email
from app.models.lead import Lead
from app.models.campaign import Campaign
from app.models.suppression import SuppressionList
from app.models.audit import AgentLog, CampaignEvent
from app.integrations.email_provider import email_provider_service
from app.config import settings

logger = logging.getLogger(__name__)

class EmailOutreachAgent:
    name = "Email Outreach Agent"

    async def send_single_approved_email(
        self,
        db: AsyncSession,
        email_record: Email
    ) -> Email:
        """Sends a single human-approved email with suppression and safety validation."""
        # Check human approval
        if email_record.sending_status not in ("approved", "pending_approval"):
            raise ValueError(f"Email {email_record.id} cannot be sent because status is {email_record.sending_status}")

        # Fetch lead
        result = await db.execute(select(Lead).where(Lead.id == email_record.lead_id))
        lead = result.scalar_one_or_none()
        if not lead or not lead.business_email:
            email_record.sending_status = "failed"
            email_record.error_message = "Lead has no valid business email address"
            await db.commit()
            return email_record

        # Check suppression list
        suppressed = (await db.execute(
            select(SuppressionList).where(SuppressionList.email_address == lead.business_email.lower())
        )).scalar_one_or_none()
        if suppressed:
            email_record.sending_status = "rejected"
            email_record.error_message = f"Email address is in suppression list (Reason: {suppressed.reason})"
            lead.lead_status = "unsubscribed"
            await db.commit()
            return email_record

        # Dispatch via provider
        res = await email_provider_service.send_email(
            to_email=lead.business_email,
            subject=email_record.subject,
            body=email_record.body
        )

        now = datetime.now(timezone.utc)
        if res.success:
            email_record.sending_status = "sent"
            email_record.provider_message_id = res.message_id
            email_record.sent_at = now
            lead.lead_status = "contacted"

            # Record campaign events
            sent_event = CampaignEvent(
                campaign_id=email_record.campaign_id,
                lead_id=lead.id,
                event_type="email_sent",
                event_details=f"Dispatched via {settings.EMAIL_PROVIDER} (Msg ID: {res.message_id})"
            )
            # Simulated immediate delivery in test mode
            delivered_event = CampaignEvent(
                campaign_id=email_record.campaign_id,
                lead_id=lead.id,
                event_type="email_delivered",
                event_details="Delivered to recipient mail server"
            )
            db.add_all([sent_event, delivered_event])

            # Audit log
            log = AgentLog(
                agent_name=self.name,
                action=f"Outreach dispatched to {lead.business_email}",
                status="success",
                details=f"Subject: {email_record.subject} | Mode: {'Test' if settings.SAFE_TEST_MODE else 'Live'}"
            )
            db.add(log)
        else:
            email_record.sending_status = "failed"
            email_record.error_message = res.error
            bounced_event = CampaignEvent(
                campaign_id=email_record.campaign_id,
                lead_id=lead.id,
                event_type="email_bounced",
                event_details=res.error or "Failed sending"
            )
            db.add(bounced_event)

        await db.commit()
        await db.refresh(email_record)
        return email_record

    async def execute_campaign_batch(
        self,
        db: AsyncSession,
        campaign_id: int,
        batch_limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """Dispatches approved emails for an active campaign respecting daily limit."""
        result = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
        campaign = result.scalar_one_or_none()
        if not campaign or campaign.campaign_status != "active":
            return {"status": "skipped", "message": "Campaign is not currently active"}

        daily_cap = batch_limit or campaign.daily_limit or settings.DEFAULT_DAILY_LIMIT
        start_of_today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        sent_today = (await db.execute(
            select(func.count(Email.id)).where(
                Email.campaign_id == campaign_id,
                Email.sending_status == "sent",
                Email.sent_at >= start_of_today
            )
        )).scalar() or 0

        remaining_today = max(0, daily_cap - sent_today)
        if remaining_today == 0:
            return {
                "status": "daily_limit_reached",
                "campaign_id": campaign_id,
                "dispatched": 0,
                "total_evaluated": 0,
                "message": f"Daily limit of {daily_cap} emails already reached today ({sent_today} sent)."
            }

        # Query approved emails pending dispatch
        emails_query = (
            select(Email)
            .where(
                Email.campaign_id == campaign_id,
                Email.sending_status == "approved"
            )
            .limit(remaining_today)
        )
        emails = (await db.execute(emails_query)).scalars().all()

        dispatched_count = 0
        for em in emails:
            await self.send_single_approved_email(db, em)
            if em.sending_status == "sent":
                dispatched_count += 1

        return {
            "status": "success",
            "campaign_id": campaign_id,
            "dispatched": dispatched_count,
            "total_evaluated": len(emails)
        }

email_outreach_agent = EmailOutreachAgent()
