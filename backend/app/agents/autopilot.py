import logging
from datetime import datetime, timezone
from typing import Dict, Any, Tuple
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models.campaign import Campaign
from app.models.email import Email
from app.models.lead import Lead
from app.models.suppression import SuppressionList
from app.models.audit import AgentLog
from app.agents.email_generation import email_generation_agent
from app.agents.email_outreach import email_outreach_agent
from app.agents.follow_up import follow_up_agent
from app.integrations.search_provider import search_provider
from app.integrations.email_provider import email_provider_service

logger = logging.getLogger(__name__)

DISCOVERY_QUERIES = {
    "laptop": [
        ("laptop dealer distributor contact email India", "Laptop Dealer & Distributor", "India"),
        ("computer laptop store sales email Bangalore Mumbai Pune", "Laptop Dealer & Distributor", "India"),
        ("refurbished laptop wholesaler email Delhi Chennai", "Laptop Dealer & Distributor", "India"),
    ],
    "board": [
        ("microcontroller dev board electronics store contact email India", "Indian Electronics Distributor", "India"),
        ("embedded hardware robotics kit manufacturer email", "Microcontroller & IoT Hardware", "Global"),
        ("IoT sensor module maker support sales email", "Microcontroller & IoT Hardware", "Global"),
    ],
    "web": [
        ("dental clinic physiotherapy clinic website email Bangalore Mumbai", "Healthcare & Clinic", "India"),
        ("pet shop veterinary grooming clinic email Delhi Pune Hyderabad", "Pet Care & Grooming", "India"),
        ("interior design studio architecture firm email Mumbai Bangalore", "Architecture & Interior Design", "India"),
        ("restaurant bakery catering service email Bangalore Pune Chennai", "Restaurant & Hospitality", "India"),
        ("real estate consultant property advisor email Mumbai Pune", "Real Estate", "India"),
        ("coaching institute academy digital agency email India", "Education & Coaching", "India"),
    ],
}

SPAM_TRIGGERS = ["free!!!", "urgent!!!", "act now", "100% free", "click here", "buy now", "guaranteed"]
PLACEHOLDER_MARKERS = ["[name]", "[company]", "[business name]", "[insert", "{name}", "{company}"]


def lead_matches_campaign(lead: Lead, campaign: Campaign) -> bool:
    """Ensures leads are strictly matched to the campaign's intended vertical (no cross-campaign mixing)."""
    ind = (lead.industry or "").lower()
    camp = (campaign.campaign_name or "").lower()

    is_laptop_camp = "laptop" in camp
    is_board_camp = any(k in camp for k in ("microcontroller", "dev board", "electronics"))
    is_web_camp = any(k in camp for k in ("richi paul", "website", "web", "automation"))

    is_laptop_lead = "laptop" in ind
    is_board_lead = any(k in ind for k in ("microcontroller", "semiconductor", "electronics", "open-source", "iot", "hardware"))
    is_demo_mfg = ind in ("manufacturing", "steel & heavy fabrication", "metal manufacturing", "industrial machinery")

    if is_laptop_camp:
        return is_laptop_lead
    if is_board_camp:
        return is_board_lead
    if is_web_camp:
        return not (is_laptop_lead or is_board_lead or is_demo_mfg)
    return True


def score_draft_quality(email_record: Email, lead: Lead, campaign: Campaign) -> Tuple[float, str]:
    """
    Rates an email draft from 0-100 across 5 quality & deliverability dimensions
    before deciding whether Autopilot can safely auto-approve it.
    """
    score = 0.0
    notes = []
    subj = (email_record.subject or "").strip()
    body = (email_record.body or "").strip()
    lower_body = body.lower()
    lower_subj = subj.lower()

    # 1. Personalization (25 pts)
    if lead and lead.company_name and lead.company_name.lower() in lower_body:
        score += 25.0
    elif lead and lead.company_name and lead.company_name.split()[0].lower() in lower_body:
        score += 18.0
    else:
        notes.append("Missing company personalization")

    # 2. Goal Alignment (25 pts)
    camp_lower = (campaign.campaign_name + " " + campaign.target_description).lower()
    if any(k in camp_lower for k in ("website", "web", "automation", "richi paul")):
        if any(k in lower_body for k in ("website", "ai", "whatsapp", "automation", "richi paul")):
            score += 25.0
        else:
            notes.append("Weak website/AI goal alignment")
    elif any(k in camp_lower for k in ("microcontroller", "board", "laptop", "sample", "review")):
        if any(k in lower_body for k in ("sample", "review", "board", "unit", "student", "github")):
            score += 25.0
        else:
            notes.append("Weak sample/review goal alignment")
    else:
        score += 20.0

    # 3. Clean Subject Line (20 pts)
    if 8 <= len(subj) <= 110 and not any(t in lower_subj for t in SPAM_TRIGGERS) and not subj.isupper():
        score += 20.0
    else:
        notes.append("Subject too long/short or spam-like")

    # 4. Concise & Natural Body (15 pts)
    word_count = len(body.split())
    has_placeholder = any(p in lower_body or p in lower_subj for p in PLACEHOLDER_MARKERS)
    has_generic = "i hope this email finds you well" in lower_body
    if 40 <= word_count <= 260 and not has_placeholder and not has_generic:
        score += 15.0
    else:
        notes.append(f"Body quality issue (words={word_count}, placeholder={has_placeholder})")

    # 5. Compliance & Opt-out (15 pts)
    if any(k in lower_body for k in ("unsubscribe", "stop", "no follow-up", "prefer not")):
        score += 15.0
    else:
        notes.append("Missing polite opt-out line")

    reason = "High quality — auto-approved" if not notes else "; ".join(notes)
    return score, reason


class AutopilotOrchestrator:
    name = "Autopilot Orchestrator"

    async def run_daily_cycle(self, db: AsyncSession, force: bool = False) -> Dict[str, Any]:
        """
        Executes the autonomous daily cycle for all active campaigns:
        1. Checks remaining daily quota per campaign.
        2. Generates drafts for eligible qualified leads.
        3. Evaluates & scores drafts (auto-approving >= 75/100).
        4. Dispatches approved batch up to daily limit.
        5. Scans due follow-ups.
        """
        if not settings.AUTOPILOT_ENABLED and not force:
            return {"status": "skipped", "message": "Autopilot is disabled in settings."}

        campaigns = (await db.execute(
            select(Campaign)
            .options(selectinload(Campaign.product))
            .where(Campaign.campaign_status == "active")
        )).scalars().all()

        if not campaigns:
            return {"status": "skipped", "message": "No active campaigns found.", "campaigns_processed": 0}

        start_of_today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        summary = []

        for camp in campaigns:
            daily_cap = camp.daily_limit or settings.DEFAULT_DAILY_LIMIT or 30
            sent_today = (await db.execute(
                select(func.count(Email.id)).where(
                    Email.campaign_id == camp.id,
                    Email.sending_status == "sent",
                    Email.sent_at >= start_of_today,
                )
            )).scalar() or 0

            remaining_today = max(0, daily_cap - sent_today)
            generated_count = 0
            approved_count = 0
            dispatched_count = 0
            followups_count = 0

            if remaining_today > 0:
                # 1. Generate drafts for eligible qualified leads not yet in this campaign
                subquery = select(Email.lead_id).where(Email.campaign_id == camp.id)
                candidate_leads = (await db.execute(
                    select(Lead)
                    .where(
                        Lead.qualification_score >= camp.min_qualification_score,
                        Lead.business_email.isnot(None),
                        Lead.id.not_in(subquery),
                    )
                    .order_by(Lead.qualification_score.desc())
                )).scalars().all()

                eligible_leads = [l for l in candidate_leads if lead_matches_campaign(l, camp)][:remaining_today]

                # Auto-discover fresh MX-verified leads if queue is below remaining daily quota
                if len(eligible_leads) < remaining_today:
                    camp_lower = (camp.campaign_name or "").lower()
                    bucket = "laptop" if "laptop" in camp_lower else ("board" if any(k in camp_lower for k in ("microcontroller", "dev board", "electronics")) else "web")
                    queries = DISCOVERY_QUERIES[bucket]
                    day_idx = datetime.now(timezone.utc).timetuple().tm_yday
                    q_text, q_ind, q_loc = queries[(day_idx + camp.id) % len(queries)]
                    needed = min(10, remaining_today - len(eligible_leads))
                    try:
                        found = await search_provider.discover_companies(query=q_text, industry=q_ind, location=q_loc, max_results=needed)
                        for item in found:
                            addr = (item.get("business_email") or "").strip().lower()
                            if not addr:
                                continue
                            if (await db.execute(select(Lead).where(Lead.business_email == addr).limit(1))).scalars().first():
                                continue
                            if (await db.execute(select(SuppressionList).where(SuppressionList.email_address == addr).limit(1))).scalars().first():
                                continue
                            mx = await email_provider_service.verify_mx_record(addr)
                            if not mx.success:
                                continue
                            new_lead = Lead(
                                company_name=item["company_name"][:250],
                                website=item.get("website"),
                                industry=q_ind,
                                location=q_loc,
                                company_description=item.get("company_description"),
                                business_email=addr,
                                contact_name=item.get("contact_name") or "Team",
                                contact_role=item.get("contact_role") or "Owner / Management",
                                source_url=item.get("source_url"),
                                qualification_score=80.0,
                                qualification_category="high_priority",
                                qualification_reason=f"Auto-discovered MX-verified {q_ind} prospect.",
                                lead_status="qualified",
                            )
                            db.add(new_lead)
                            await db.commit()
                            await db.refresh(new_lead)
                            eligible_leads.append(new_lead)
                    except Exception as disc_err:
                        logger.warning(f"[Autopilot Discovery] {disc_err}")

                for lead in eligible_leads:
                    # Skip suppressed leads
                    supp = (await db.execute(
                        select(SuppressionList).where(SuppressionList.email_address == lead.business_email.lower()).limit(1)
                    )).scalars().first()
                    if supp:
                        continue
                    await email_generation_agent.run(
                        db=db,
                        lead=lead,
                        campaign=camp,
                        product=camp.product,
                        email_type="initial_outreach",
                    )
                    generated_count += 1

                # 2. Score & intelligently auto-approve pending drafts
                pending_emails = (await db.execute(
                    select(Email)
                    .options(selectinload(Email.lead))
                    .where(
                        Email.campaign_id == camp.id,
                        Email.sending_status.in_(["draft", "pending_approval"]),
                    )
                )).scalars().all()

                for em in pending_emails:
                    if not em.lead:
                        continue
                    q_score, q_reason = score_draft_quality(em, em.lead, camp)
                    if q_score >= 75.0:
                        em.sending_status = "approved"
                        approved_count += 1
                    else:
                        logger.info(f"[Autopilot] Held draft #{em.id} (score={q_score}): {q_reason}")

                await db.commit()

                # 3. Dispatch approved batch up to remaining_today
                dispatch_res = await email_outreach_agent.execute_campaign_batch(
                    db=db,
                    campaign_id=camp.id,
                    batch_limit=remaining_today,
                )
                dispatched_count = dispatch_res.get("dispatched", 0)

            # 4. Scan due follow-ups
            fups = await follow_up_agent.scan_and_generate_follow_ups(db=db, campaign_id=camp.id)
            followups_count = len(fups)

            summary.append({
                "campaign_id": camp.id,
                "campaign_name": camp.campaign_name,
                "daily_cap": daily_cap,
                "sent_today_before": sent_today,
                "generated": generated_count,
                "auto_approved": approved_count,
                "dispatched": dispatched_count,
                "follow_ups": followups_count,
            })

        total_dispatched = sum(s["dispatched"] for s in summary)
        total_generated = sum(s["generated"] for s in summary)
        db.add(AgentLog(
            agent_name=self.name,
            action=f"Daily Autopilot cycle completed across {len(summary)} active campaigns",
            status="success",
            details=f"Generated {total_generated} drafts, dispatched {total_dispatched} emails.",
        ))
        await db.commit()

        return {
            "status": "success",
            "campaigns_processed": len(summary),
            "total_generated": total_generated,
            "total_dispatched": total_dispatched,
            "campaigns": summary,
        }


autopilot_orchestrator = AutopilotOrchestrator()
