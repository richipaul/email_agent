from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.campaign import Campaign
from app.models.product import Product
from app.models.lead import Lead
from app.models.email import Email
from app.models.audit import AgentLog
from app.schemas.campaign import CampaignCreate, CampaignUpdate, CampaignResponse
from app.agents.email_generation import email_generation_agent
from app.agents.email_outreach import email_outreach_agent
from app.agents.follow_up import follow_up_agent
from app.agents.autopilot import lead_matches_campaign

router = APIRouter(prefix="/api/campaigns", tags=["Campaigns"])

@router.post("", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
async def create_campaign(payload: CampaignCreate, db: AsyncSession = Depends(get_db)):
    # Verify product exists
    product = (await db.execute(select(Product).where(Product.id == payload.product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=400, detail="Invalid product_id: product does not exist")

    campaign = Campaign(**payload.model_dump())
    db.add(campaign)
    await db.commit()
    await db.refresh(campaign)

    # Re-fetch with relationship
    res = await db.execute(
        select(Campaign).options(selectinload(Campaign.product)).where(Campaign.id == campaign.id)
    )
    return res.scalar_one()

@router.get("", response_model=List[CampaignResponse])
async def list_campaigns(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Campaign).options(selectinload(Campaign.product)).order_by(desc(Campaign.created_at))
    )
    campaigns = result.scalars().all()

    response_items = []
    for c in campaigns:
        # Count total emails and sent emails
        total_emails = (await db.execute(
            select(func.count(Email.id)).where(Email.campaign_id == c.id)
        )).scalar() or 0

        sent_emails = (await db.execute(
            select(func.count(Email.id)).where(Email.campaign_id == c.id, Email.sending_status == "sent")
        )).scalar() or 0

        item = CampaignResponse.model_validate(c)
        item.total_leads = total_emails
        item.sent_count = sent_emails
        response_items.append(item)

    return response_items

@router.get("/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Campaign).options(selectinload(Campaign.product)).where(Campaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    total_emails = (await db.execute(
        select(func.count(Email.id)).where(Email.campaign_id == campaign.id)
    )).scalar() or 0

    sent_emails = (await db.execute(
        select(func.count(Email.id)).where(Email.campaign_id == campaign.id, Email.sending_status == "sent")
    )).scalar() or 0

    item = CampaignResponse.model_validate(campaign)
    item.total_leads = total_emails
    item.sent_count = sent_emails
    return item

@router.put("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(campaign_id: int, payload: CampaignUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Campaign).options(selectinload(Campaign.product)).where(Campaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(campaign, field, value)

    await db.commit()
    await db.refresh(campaign)
    return campaign

@router.post("/{campaign_id}/approve")
async def approve_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Approves campaign after human review, changing status to approved."""
    campaign = (await db.execute(select(Campaign).where(Campaign.id == campaign_id))).scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    campaign.campaign_status = "approved"
    db.add(AgentLog(
        agent_name="Campaign Manager",
        action=f"Campaign #{campaign_id} approved by user",
        status="success",
        details="Campaign status set to 'approved'."
    ))
    await db.commit()
    return {"status": "success", "campaign_status": "approved"}


@router.post("/{campaign_id}/approve-all-emails")
async def approve_all_campaign_emails(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Approves all draft/pending_approval emails for this campaign."""
    campaign = (await db.execute(select(Campaign).where(Campaign.id == campaign_id))).scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    result = await db.execute(
        select(Email).where(
            Email.campaign_id == campaign_id,
            Email.sending_status.in_(["draft", "pending_approval"])
        )
    )
    emails = result.scalars().all()
    for em in emails:
        em.sending_status = "approved"

    db.add(AgentLog(
        agent_name="Campaign Manager",
        action=f"Approved {len(emails)} email drafts for Campaign #{campaign_id}",
        status="success",
        details=f"Marked {len(emails)} drafts as approved for dispatch."
    ))
    await db.commit()
    return {"status": "success", "approved_count": len(emails)}

@router.post("/{campaign_id}/start")
async def start_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Starts or resumes an approved campaign."""
    campaign = (await db.execute(select(Campaign).where(Campaign.id == campaign_id))).scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    campaign.campaign_status = "active"
    db.add(AgentLog(
        agent_name="Campaign Manager",
        action=f"Campaign #{campaign_id} started/resumed",
        status="success",
        details="Outreach execution active."
    ))
    await db.commit()
    return {"status": "success", "campaign_status": "active"}

@router.post("/{campaign_id}/pause")
async def pause_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    campaign = (await db.execute(select(Campaign).where(Campaign.id == campaign_id))).scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    campaign.campaign_status = "paused"
    db.add(AgentLog(
        agent_name="Campaign Manager",
        action=f"Campaign #{campaign_id} paused",
        status="info",
        details="Outreach paused by user."
    ))
    await db.commit()
    return {"status": "success", "campaign_status": "paused"}

@router.post("/{campaign_id}/stop")
async def stop_campaign(campaign_id: int, db: AsyncSession = Depends(get_db)):
    campaign = (await db.execute(select(Campaign).where(Campaign.id == campaign_id))).scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    campaign.campaign_status = "stopped"
    db.add(AgentLog(
        agent_name="Campaign Manager",
        action=f"Campaign #{campaign_id} stopped",
        status="info",
        details="Campaign halted."
    ))
    await db.commit()
    return {"status": "success", "campaign_status": "stopped"}

@router.post("/{campaign_id}/generate-emails")
async def generate_campaign_emails(campaign_id: int, max_drafts: Optional[int] = None, db: AsyncSession = Depends(get_db)):
    """Generates personalized email drafts for qualified leads that don't have an email in this campaign yet."""
    campaign = (await db.execute(
        select(Campaign).options(selectinload(Campaign.product)).where(Campaign.id == campaign_id)
    )).scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    draft_limit = max_drafts or campaign.daily_limit or 25

    # Select leads that meet or exceed the campaign qualification score,
    # match the campaign vertical, and don't already have an email in this campaign
    subquery = select(Email.lead_id).where(Email.campaign_id == campaign_id)
    leads_query = (
        select(Lead)
        .where(
            Lead.qualification_score >= campaign.min_qualification_score,
            Lead.id.not_in(subquery)
        )
    )
    candidate_leads = (await db.execute(leads_query)).scalars().all()
    eligible_leads = [l for l in candidate_leads if lead_matches_campaign(l, campaign)][:draft_limit]

    generated_emails = []
    for lead in eligible_leads:
        draft = await email_generation_agent.run(
            db=db,
            lead=lead,
            campaign=campaign,
            product=campaign.product,
            email_type="initial_outreach"
        )
        generated_emails.append(draft)

    return {
        "status": "success",
        "eligible_leads_found": len(eligible_leads),
        "drafts_generated": len(generated_emails)
    }

@router.post("/{campaign_id}/dispatch")
async def dispatch_approved_emails(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Executes a batch dispatch of approved emails according to campaign daily limit."""
    res = await email_outreach_agent.execute_campaign_batch(db=db, campaign_id=campaign_id)
    return res

@router.post("/{campaign_id}/scan-followups")
async def trigger_followup_scan(campaign_id: int, db: AsyncSession = Depends(get_db)):
    """Scans for leads requiring follow-up in this campaign."""
    followups = await follow_up_agent.scan_and_generate_follow_ups(db=db, campaign_id=campaign_id)
    return {
        "status": "success",
        "follow_ups_created": len(followups)
    }
