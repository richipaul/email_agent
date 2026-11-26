from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.conversation import Conversation, Message
from app.models.lead import Lead
from app.schemas.conversation import ConversationResponse, MessageResponse, SendReplyRequest
from app.agents.reply_management import reply_management_agent
from app.integrations.email_provider import email_provider_service
from app.integrations.inbox_reader import sync_gmail_inbox

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


@router.post("/sync-inbox")
async def trigger_inbox_sync(db: AsyncSession = Depends(get_db)):
    """Pulls real replies from Gmail INBOX, classifies them, and sends executive auto-replies when enabled."""
    return await sync_gmail_inbox(db=db)

@router.get("", response_model=List[ConversationResponse])
async def list_conversations(
    status: Optional[str] = None,
    limit: int = Query(default=50, le=100),
    db: AsyncSession = Depends(get_db)
):
    query = (
        select(Conversation)
        .options(selectinload(Conversation.lead), selectinload(Conversation.messages))
        .order_by(desc(Conversation.latest_message_at))
    )
    if status and status != "All":
        query = query.where(Conversation.conversation_status == status)

    result = await db.execute(query.limit(limit))
    conversations = result.scalars().all()

    response_list = []
    for c in conversations:
        item = ConversationResponse(
            id=c.id,
            lead_id=c.lead_id,
            campaign_id=c.campaign_id,
            conversation_status=c.conversation_status,
            latest_message_at=c.latest_message_at,
            created_at=c.created_at,
            company_name=c.lead.company_name if c.lead else None,
            contact_name=c.lead.contact_name if c.lead else None,
            business_email=c.lead.business_email if c.lead else None,
            messages=[MessageResponse.model_validate(m) for m in c.messages]
        )
        response_list.append(item)

    return response_list

@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(conversation_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.lead), selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Conversation not found")

    return ConversationResponse(
        id=c.id,
        lead_id=c.lead_id,
        campaign_id=c.campaign_id,
        conversation_status=c.conversation_status,
        latest_message_at=c.latest_message_at,
        created_at=c.created_at,
        company_name=c.lead.company_name if c.lead else None,
        contact_name=c.lead.contact_name if c.lead else None,
        business_email=c.lead.business_email if c.lead else None,
        messages=[MessageResponse.model_validate(m) for m in c.messages]
    )

@router.post("/{conversation_id}/simulate-inbound", response_model=MessageResponse)
async def simulate_inbound_message(
    conversation_id: int,
    body: str,
    subject: str = "Re: Our previous conversation",
    db: AsyncSession = Depends(get_db)
):
    """Simulates an incoming prospect reply to trigger the Reply Management Agent."""
    msg = await reply_management_agent.classify_and_process_reply(
        db=db,
        conversation_id=conversation_id,
        incoming_text=body,
        incoming_subject=subject
    )
    return MessageResponse.model_validate(msg)

@router.post("/{conversation_id}/reply", response_model=MessageResponse)
async def send_manual_reply(
    conversation_id: int,
    payload: SendReplyRequest,
    db: AsyncSession = Depends(get_db)
):
    """User manually writes and sends a reply in this conversation thread."""
    result = await db.execute(
        select(Conversation).options(selectinload(Conversation.lead)).where(Conversation.id == conversation_id)
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    lead_email = conv.lead.business_email if conv.lead else "prospect@example.com"
    subject = payload.subject or "Re: Outreach Discussion"

    # Send through provider abstraction
    await email_provider_service.send_email(
        to_email=lead_email,
        subject=subject,
        body=payload.body
    )

    now = datetime.now(timezone.utc)
    message = Message(
        conversation_id=conv.id,
        direction="outbound",
        subject=subject,
        body=payload.body,
        sent_at=now,
        reply_approved=True
    )
    db.add(message)
    conv.latest_message_at = now
    await db.commit()
    await db.refresh(message)

    return MessageResponse.model_validate(message)

@router.post("/{conversation_id}/approve-draft/{message_id}", response_model=MessageResponse)
async def approve_ai_draft_reply(
    conversation_id: int,
    message_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Approves an AI-suggested draft response and sends it out to the prospect."""
    result = await db.execute(
        select(Conversation).options(selectinload(Conversation.lead)).where(Conversation.id == conversation_id)
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msg_res = await db.execute(select(Message).where(Message.id == message_id, Message.conversation_id == conversation_id))
    inbound_msg = msg_res.scalar_one_or_none()
    if not inbound_msg or not inbound_msg.ai_draft_reply:
        raise HTTPException(status_code=400, detail="No AI draft reply available on this message")

    now = datetime.now(timezone.utc)
    lead_email = conv.lead.business_email if conv.lead else "prospect@example.com"
    subject = f"Re: {inbound_msg.subject}"

    # Dispatch via email service
    await email_provider_service.send_email(
        to_email=lead_email,
        subject=subject,
        body=inbound_msg.ai_draft_reply
    )

    outbound = Message(
        conversation_id=conv.id,
        direction="outbound",
        subject=subject,
        body=inbound_msg.ai_draft_reply,
        sent_at=now,
        reply_approved=True
    )
    inbound_msg.reply_approved = True
    db.add(outbound)
    conv.latest_message_at = now
    await db.commit()
    await db.refresh(outbound)

    return MessageResponse.model_validate(outbound)
