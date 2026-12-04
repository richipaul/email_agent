import asyncio
import email
import imaplib
import logging
import re
from email.header import decode_header
from email.utils import parseaddr
from typing import Dict, Any, List
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.lead import Lead
from app.models.email import Email as OutboundEmail
from app.models.conversation import Conversation
from app.models.suppression import SuppressionList
from app.models.audit import CampaignEvent, AgentLog
from app.agents.reply_management import reply_management_agent

logger = logging.getLogger(__name__)


def _decode_mime_header(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for text, charset in parts:
        if isinstance(text, bytes):
            decoded.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(text)
    return "".join(decoded).strip()


def _extract_plain_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp.lower():
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace").strip()
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            return payload.decode(charset, errors="replace").strip()
    return ""


def _fetch_recent_gmail_messages_sync(user: str, password: str, max_messages: int = 35) -> List[Dict[str, str]]:
    """Fetches recent messages from Gmail INBOX via IMAP4_SSL."""
    results: List[Dict[str, str]] = []
    with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=20) as mail:
        mail.login(user, password)
        mail.select("INBOX")
        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return results

        ids = data[0].split()[-max_messages:]
        for msg_num in reversed(ids):
            res_status, msg_data = mail.fetch(msg_num, "(RFC822)")
            if res_status != "OK" or not msg_data or not msg_data[0]:
                continue
            raw_bytes = msg_data[0][1]
            if not isinstance(raw_bytes, bytes):
                continue
            msg = email.message_from_bytes(raw_bytes)
            _, from_addr = parseaddr(msg.get("From", ""))
            from_addr = (from_addr or "").strip().lower()
            subject = _decode_mime_header(msg.get("Subject", ""))
            msg_id = (msg.get("Message-ID") or f"imap-{msg_num.decode()}").strip()
            body = _extract_plain_text(msg)
            results.append({
                "message_id": msg_id,
                "from_email": from_addr,
                "subject": subject or "(No Subject)",
                "body": body or "(Empty message body)",
            })
    return results


async def sync_gmail_inbox(db: AsyncSession, max_messages: int = 35) -> Dict[str, Any]:
    """
    Syncs real replies from Gmail INBOX, matches them to ProspectAI leads/campaigns,
    classifies intent, and auto-replies when enabled.
    """
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        return {"status": "skipped", "message": "Gmail credentials not configured.", "processed": 0, "auto_replied": 0}

    try:
        raw_messages = await asyncio.to_thread(
            _fetch_recent_gmail_messages_sync,
            settings.SMTP_USER,
            settings.SMTP_PASSWORD,
            max_messages,
        )
    except Exception as e:
        logger.error(f"Gmail IMAP sync error: {e}")
        return {"status": "error", "message": str(e), "processed": 0, "auto_replied": 0}

    # Load all leads for matching
    leads = (await db.execute(select(Lead))).scalars().all()
    email_to_lead = {l.business_email.lower(): l for l in leads if l.business_email}
    domain_to_lead = {}
    for l in leads:
        if l.business_email and "@" in l.business_email:
            dom = l.business_email.lower().split("@", 1)[1]
            if dom not in ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com"):
                domain_to_lead[dom] = l

    own_email = settings.SMTP_USER.lower()
    processed_count = 0
    auto_replied_count = 0
    matched_details = []

    for item in raw_messages:
        from_email = item["from_email"]
        msg_id = item["message_id"]
        subject = item["subject"]
        body = item["body"]

        if not from_email or from_email == own_email:
            continue

        # Auto-suppress bounced recipient addresses from mailer-daemon notices
        if "mailer-daemon" in from_email or "postmaster" in from_email:
            if any(b in body.lower() for b in ("address not found", "message not delivered", "550 5.1.1", "user unknown", "does not exist")):
                for bounced_addr in set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", body)):
                    b_addr = bounced_addr.lower()
                    if b_addr == own_email or "googlemail.com" in b_addr or "google.com" in b_addr:
                        continue
                    matched_lead = email_to_lead.get(b_addr)
                    if matched_lead:
                        matched_lead.lead_status = "bounced"
                        if not (await db.execute(select(SuppressionList).where(SuppressionList.email_address == b_addr).limit(1))).scalars().first():
                            db.add(SuppressionList(email_address=b_addr, reason="Auto-suppressed from Gmail bounce notice"))
                            await db.commit()
            continue

        # Skip already-ingested Gmail Message-IDs
        already = (await db.execute(
            select(CampaignEvent).where(
                CampaignEvent.event_type == "gmail_ingested",
                CampaignEvent.event_details == msg_id,
            ).limit(1)
        )).scalars().first()
        if already:
            continue

        # Match lead by exact email or corporate domain
        lead = email_to_lead.get(from_email)
        if not lead and "@" in from_email:
            dom = from_email.split("@", 1)[1]
            lead = domain_to_lead.get(dom)

        if not lead:
            continue

        # Find latest campaign for this lead
        last_sent = (await db.execute(
            select(OutboundEmail).where(OutboundEmail.lead_id == lead.id).order_by(desc(OutboundEmail.created_at)).limit(1)
        )).scalars().first()
        if not last_sent:
            continue

        # Find or create Conversation
        conv = (await db.execute(
            select(Conversation).where(
                Conversation.lead_id == lead.id,
                Conversation.campaign_id == last_sent.campaign_id,
            ).limit(1)
        )).scalars().first()
        if not conv:
            conv = Conversation(
                lead_id=lead.id,
                campaign_id=last_sent.campaign_id,
                conversation_status="open",
            )
            db.add(conv)
            await db.commit()
            await db.refresh(conv)

        # Record ingestion event before processing to prevent duplicates
        db.add(CampaignEvent(
            campaign_id=last_sent.campaign_id,
            lead_id=lead.id,
            event_type="gmail_ingested",
            event_details=msg_id,
        ))
        await db.commit()

        msg_record = await reply_management_agent.classify_and_process_reply(
            db=db,
            conversation_id=conv.id,
            incoming_text=body[:4000],
            incoming_subject=subject[:280],
            auto_reply=settings.AUTO_REPLY_ENABLED,
        )
        processed_count += 1
        if msg_record.reply_approved:
            auto_replied_count += 1
        matched_details.append({
            "company": lead.company_name,
            "from": from_email,
            "classification": msg_record.classification,
            "auto_replied": msg_record.reply_approved,
        })

    if processed_count > 0:
        db.add(AgentLog(
            agent_name="Gmail Inbox Monitor",
            action=f"Synced {processed_count} new replies from {settings.SMTP_USER}",
            status="success",
            details=f"Processed {processed_count} replies, auto-replied to {auto_replied_count}.",
        ))
        await db.commit()

    return {
        "status": "success",
        "scanned": len(raw_messages),
        "processed": processed_count,
        "auto_replied": auto_replied_count,
        "details": matched_details,
    }
