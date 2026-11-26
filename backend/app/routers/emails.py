from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.email import Email
from app.models.lead import Lead
from app.schemas.email import EmailCreate, EmailUpdate, EmailResponse
from app.agents.email_outreach import email_outreach_agent

router = APIRouter(prefix="/api/emails", tags=["Emails"])

@router.get("", response_model=List[EmailResponse])
async def list_emails(
    campaign_id: Optional[int] = None,
    lead_id: Optional[int] = None,
    sending_status: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db)
):
    query = select(Email).options(selectinload(Email.lead))

    if campaign_id:
        query = query.where(Email.campaign_id == campaign_id)
    if lead_id:
        query = query.where(Email.lead_id == lead_id)
    if sending_status and sending_status != "All":
        query = query.where(Email.sending_status == sending_status)

    query = query.order_by(desc(Email.created_at)).limit(limit).offset(offset)
    result = await db.execute(query)
    emails = result.scalars().all()

    response_list = []
    for em in emails:
        resp = EmailResponse.model_validate(em)
        if em.lead:
            resp.company_name = em.lead.company_name
            resp.recipient_email = em.lead.business_email
        response_list.append(resp)

    return response_list

@router.get("/{email_id}", response_model=EmailResponse)
async def get_email(email_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Email).options(selectinload(Email.lead)).where(Email.id == email_id))
    email_record = result.scalar_one_or_none()
    if not email_record:
        raise HTTPException(status_code=404, detail="Email not found")

    resp = EmailResponse.model_validate(email_record)
    if email_record.lead:
        resp.company_name = email_record.lead.company_name
        resp.recipient_email = email_record.lead.business_email
    return resp

@router.put("/{email_id}", response_model=EmailResponse)
async def update_email(email_id: int, payload: EmailUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Email).options(selectinload(Email.lead)).where(Email.id == email_id))
    email_record = result.scalar_one_or_none()
    if not email_record:
        raise HTTPException(status_code=404, detail="Email not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(email_record, field, value)

    await db.commit()
    await db.refresh(email_record)

    resp = EmailResponse.model_validate(email_record)
    if email_record.lead:
        resp.company_name = email_record.lead.company_name
        resp.recipient_email = email_record.lead.business_email
    return resp

@router.post("/{email_id}/approve", response_model=EmailResponse)
async def approve_email(email_id: int, db: AsyncSession = Depends(get_db)):
    """User approves this email draft for delivery."""
    result = await db.execute(select(Email).options(selectinload(Email.lead)).where(Email.id == email_id))
    email_record = result.scalar_one_or_none()
    if not email_record:
        raise HTTPException(status_code=404, detail="Email not found")

    email_record.sending_status = "approved"
    await db.commit()
    await db.refresh(email_record)

    resp = EmailResponse.model_validate(email_record)
    if email_record.lead:
        resp.company_name = email_record.lead.company_name
        resp.recipient_email = email_record.lead.business_email
    return resp

@router.post("/{email_id}/reject", response_model=EmailResponse)
async def reject_email(email_id: int, db: AsyncSession = Depends(get_db)):
    """User rejects this email draft."""
    result = await db.execute(select(Email).options(selectinload(Email.lead)).where(Email.id == email_id))
    email_record = result.scalar_one_or_none()
    if not email_record:
        raise HTTPException(status_code=404, detail="Email not found")

    email_record.sending_status = "rejected"
    await db.commit()
    await db.refresh(email_record)

    resp = EmailResponse.model_validate(email_record)
    if email_record.lead:
        resp.company_name = email_record.lead.company_name
        resp.recipient_email = email_record.lead.business_email
    return resp

@router.post("/{email_id}/send", response_model=EmailResponse)
async def send_approved_email(email_id: int, db: AsyncSession = Depends(get_db)):
    """Sends a single approved email."""
    result = await db.execute(select(Email).options(selectinload(Email.lead)).where(Email.id == email_id))
    email_record = result.scalar_one_or_none()
    if not email_record:
        raise HTTPException(status_code=404, detail="Email not found")

    updated_email = await email_outreach_agent.send_single_approved_email(db=db, email_record=email_record)
    resp = EmailResponse.model_validate(updated_email)
    if updated_email.lead:
        resp.company_name = updated_email.lead.company_name
        resp.recipient_email = updated_email.lead.business_email
    return resp
