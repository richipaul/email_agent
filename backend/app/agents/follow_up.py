import logging
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.models.lead import Lead
from app.models.email import Email
from app.models.campaign import Campaign
from app.models.product import Product
from app.models.suppression import SuppressionList
from app.models.audit import AgentLog
from app.agents.email_generation import email_generation_agent
from app.config import settings

logger = logging.getLogger(__name__)

class FollowUpAgent:
    name = "Follow-up Agent"

    async def scan_and_generate_follow_ups(
        self,
        db: AsyncSession,
        campaign_id: int
    ) -> List[Email]:
        """Scans for leads that were contacted at least MIN_FOLLOW_UP_DAYS ago with no reply, and queues capped follow-ups."""
        log_entry = AgentLog(
            agent_name=self.name,
            action=f"Scanning follow-ups for campaign #{campaign_id}",
            status="running",
            details=f"Checking rules: min {settings.MIN_FOLLOW_UP_DAYS} days delay, max {settings.MAX_FOLLOW_UPS_PER_LEAD} follow-ups."
        )
        db.add(log_entry)
        await db.commit()

        try:
            campaign = (await db.execute(select(Campaign).where(Campaign.id == campaign_id))).scalar_one_or_none()
            if not campaign:
                raise ValueError(f"Campaign {campaign_id} not found")

            product = (await db.execute(select(Product).where(Product.id == campaign.product_id))).scalar_one_or_none()
            if not product:
                raise ValueError(f"Product for campaign {campaign_id} not found")

            threshold_date = datetime.now(timezone.utc) - timedelta(days=settings.MIN_FOLLOW_UP_DAYS)

            # Query leads contacted in this campaign who have NOT replied, unsubscribed, or bounced
            leads_query = (
                select(Lead)
                .join(Email, Email.lead_id == Lead.id)
                .where(
                    Email.campaign_id == campaign_id,
                    Email.sending_status == "sent",
                    Email.sent_at <= threshold_date,
                    Lead.lead_status.in_(["contacted", "email_generated"]) # No reply received yet
                )
                .distinct()
            )
            leads = (await db.execute(leads_query)).scalars().all()

            queued_followups: List[Email] = []
            for lead in leads:
                # Check suppression
                if lead.business_email:
                    is_suppressed = (await db.execute(
                        select(SuppressionList).where(SuppressionList.email_address == lead.business_email.lower())
                    )).scalar_one_or_none()
                    if is_suppressed:
                        continue

                # Count previous emails sent to this lead in this campaign
                previous_emails = (await db.execute(
                    select(Email).where(
                        Email.campaign_id == campaign_id,
                        Email.lead_id == lead.id
                    )
                )).scalars().all()

                sent_count = len([e for e in previous_emails if e.sending_status == "sent"])
                # Cap check
                if sent_count >= (1 + settings.MAX_FOLLOW_UPS_PER_LEAD):
                    continue

                # Check if there's already an unapproved draft pending
                has_pending = any(e.sending_status in ("pending_approval", "approved") for e in previous_emails)
                if has_pending:
                    continue

                email_type = f"follow_up_{sent_count}"
                draft = await email_generation_agent.run(
                    db=db,
                    lead=lead,
                    campaign=campaign,
                    product=product,
                    email_type=email_type
                )
                queued_followups.append(draft)

            log_entry.status = "success"
            log_entry.details = f"Scanned {len(leads)} contacted leads. Created {len(queued_followups)} follow-up drafts for review."
            await db.commit()

            return queued_followups

        except Exception as e:
            log_entry.status = "failed"
            log_entry.details = f"Follow-up scan failed: {str(e)}"
            await db.commit()
            raise e

follow_up_agent = FollowUpAgent()
