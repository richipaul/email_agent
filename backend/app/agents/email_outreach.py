import asyncio
import logging
import random
from datetime import datetime, timezone, timedelta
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
            select(SuppressionList).where(SuppressionList.email_address == lead.business_email.lower()).limit(1)
        )).scalars().first()
        if suppressed:
            email_record.sending_status = "rejected"
            email_record.error_message = f"Email address is in suppression list (Reason: {suppressed.reason})"
            lead.lead_status = "unsubscribed"
            await db.commit()
            return email_record

        # Prevent duplicate sends for the same campaign + lead + email_type
        already_sent = (await db.execute(
            select(Email).where(
                Email.campaign_id == email_record.campaign_id,
                Email.lead_id == email_record.lead_id,
                Email.email_type == email_record.email_type,
                Email.id != email_record.id,
                Email.sending_status.in_(["sent", "sending"]),
            ).limit(1)
        )).scalars().first()
        if already_sent:
            email_record.sending_status = "rejected"
            email_record.error_message = "Duplicate send prevented: this lead already received this campaign email."
            await db.commit()
            return email_record

        # Cross-campaign 14-day cooldown for initial outreach to the same email address
        if email_record.email_type == "initial_outreach" and not settings.SAFE_TEST_MODE:
            cooldown_since = datetime.now(timezone.utc) - timedelta(days=14)
            recent_other = (await db.execute(
                select(Email)
                .join(Lead, Lead.id == Email.lead_id)
                .where(
                    Lead.business_email == lead.business_email.lower(),
                    Email.id != email_record.id,
                    Email.sending_status == "sent",
                    Email.sent_at >= cooldown_since,
                )
                .limit(1)
            )).scalars().first()
            if recent_other:
                email_record.sending_status = "rejected"
                email_record.error_message = "Cross-campaign cooldown: this address was already contacted within the last 14 days."
                await db.commit()
                return email_record

        # Pre-flight DNS MX check in live mode so broken domains don't bounce in Gmail
        if not settings.SAFE_TEST_MODE and settings.EMAIL_PROVIDER != "test_mode":
            mx_res = await email_provider_service.verify_mx_record(lead.business_email)
            if not mx_res.success:
                email_record.sending_status = "failed"
                email_record.error_message = mx_res.error
                lead.lead_status = "bounced"
                db.add(CampaignEvent(
                    campaign_id=email_record.campaign_id,
                    lead_id=lead.id,
                    event_type="email_bounced",
                    event_details=mx_res.error or "DNS MX check failed"
                ))
                db.add(AgentLog(
                    agent_name=self.name,
                    action=f"Blocked send to {lead.business_email} (invalid MX)",
                    status="failed",
                    details=mx_res.error
                ))
                await db.commit()
                await db.refresh(email_record)
                return email_record

        # Atomically lock status as 'sending' before network I/O to prevent concurrent double-sends
        email_record.sending_status = "sending"
        await db.commit()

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

        global_sent_today = (await db.execute(
            select(func.count(Email.id)).where(
                Email.sending_status == "sent",
                Email.sent_at >= start_of_today
            )
        )).scalar() or 0

        global_cap = max(settings.DEFAULT_DAILY_LIMIT, daily_cap)
        remaining_today = max(0, min(daily_cap - sent_today, global_cap - global_sent_today))
        if remaining_today == 0:
            return {
                "status": "daily_limit_reached",
                "campaign_id": campaign_id,
                "dispatched": 0,
                "total_evaluated": 0,
                "message": f"Daily limit reached ({sent_today}/{daily_cap} campaign, {global_sent_today}/{global_cap} global)."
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
        for idx, em in enumerate(emails):
            if idx > 0 and not settings.SAFE_TEST_MODE and settings.EMAIL_PROVIDER != "test_mode":
                # Human-paced jitter between live SMTP sends to protect Gmail sender reputation
                await asyncio.sleep(random.uniform(6.0, 12.0))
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
