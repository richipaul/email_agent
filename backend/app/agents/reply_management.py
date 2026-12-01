import json
import logging
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.lead import Lead
from app.models.campaign import Campaign
from app.models.conversation import Conversation, Message
from app.models.suppression import SuppressionList
from app.models.audit import AgentLog, CampaignEvent
from app.integrations.llm_client import llm_client
from app.integrations.email_provider import email_provider_service
from app.config import settings

logger = logging.getLogger(__name__)

VALID_CLASSIFICATIONS = [
    "interested",
    "meeting_requested",
    "asking_for_information",
    "needs_follow_up",
    "not_interested",
    "rejected",
    "out_of_office",
    "unsubscribe_request",
    "bounce",
    "unclear_human_review",
]

SAFE_AUTO_REPLY_CATEGORIES = {
    "interested",
    "meeting_requested",
    "asking_for_information",
    "needs_follow_up",
}

SENSITIVE_KEYWORDS = [
    "contract",
    "nda",
    "legal",
    "invoice",
    "payment",
    "wire transfer",
    "credit card",
    "bank",
    "customs fee",
]


def _build_executive_sample_reply(
    company: str,
    industry: str,
    incoming_text: str,
    classification: str,
    campaign_name: str = "",
) -> str:
    """
    Analyzes corporate HR / PR / business-owner cues in the reply and crafts a
    polite, catchy, deal-advancing response tailored to the campaign's exact goal:
    - Website & 24/7 WhatsApp/Calling AI Agents (Richi Paul)
    - Free Microcontroller / Dev Board Samples
    - Free Review Laptops
    """
    lower = incoming_text.lower()
    camp_lower = (campaign_name or "").lower()
    is_web_ai_deal = any(k in camp_lower for k in ("richi paul", "website", "web", "automation"))
    is_hardware_board = any(
        k in (industry or "").lower() or k in camp_lower
        for k in ("microcontroller", "semiconductor", "electronics", "open-source", "iot", "hardware")
    )
    item_label = "sample development board" if is_hardware_board else "review / evaluation unit"

    if is_web_ai_deal and classification in SAFE_AUTO_REPLY_CATEGORIES:
        if any(k in lower for k in ["price", "cost", "budget", "quote", "charge", "how much"]):
            return (
                f"Hi {company} team,\n\n"
                f"Thank you for getting back to me! Pricing depends on whether you want a fast modern website, "
                f"a 24/7 WhatsApp/customer-support AI agent (that replies automatically when you're unavailable), or both together.\n\n"
                f"I keep things simple and affordable for growing businesses. Could you share 1-2 lines on what you'd like to improve first "
                f"(website, WhatsApp auto-replies, or booking automation) so I can send a clear, no-obligation outline?\n\n"
                f"Best regards,\nRichi Paul\nWebsite Developer | AI Automation Builder\nantrix.ai.18@gmail.com"
            )
        if any(k in lower for k in ["call", "meeting", "schedule", "time", "chat", "talk", "demo", "ideas", "yes", "sure", "interested"]):
            return (
                f"Hi {company} team,\n\n"
                f"That's great to hear — thank you for replying!\n\n"
                f"I'd be happy to show you a quick, practical walkthrough of how a modernized website and a 24/7 AI assistant "
                f"(handling WhatsApp messages, customer questions, and bookings automatically when your team is away) would look for {company}.\n\n"
                f"What day or time works best for a brief 10-minute chat, or would you prefer I send over 2-3 tailored ideas right here by email first?\n\n"
                f"Best regards,\nRichi Paul\nWebsite Developer | AI Automation Builder\nantrix.ai.18@gmail.com"
            )
        return (
            f"Hi {company} team,\n\n"
            f"Thank you so much for your reply!\n\n"
            f"To share briefly: I help businesses like {company} launch clean, high-converting websites and custom AI agents "
            f"that automatically answer customer inquiries on your site or WhatsApp 24/7 when you're busy or closed.\n\n"
            f"Would you like me to put together 2 quick, tailored ideas for {company} to review?\n\n"
            f"Best regards,\nRichi Paul\nWebsite Developer | AI Automation Builder\nantrix.ai.18@gmail.com"
        )

    if classification == "unsubscribe_request":
        return (
            f"Thank you for letting me know. I have removed your address immediately and will not send any further follow-ups. "
            f"Wishing the {company} team all the best."
        )

    if classification in ("not_interested", "rejected"):
        return (
            f"Thank you very much for taking the time to reply and let me know. I completely understand and appreciate your honesty. "
            f"Wishing {company} continued success!"
        )

    if classification in ("out_of_office", "bounce"):
        return ""

    # Analyze specific corporate HR / PR / Manager cues
    if any(k in lower for k in ["form", "portal", "link", "apply", "register", "ticket"]):
        return (
            f"Thank you so much for the quick response and for pointing me in the right direction!\n\n"
            f"I will submit my details through that channel right away. Just so you have a quick summary on hand: "
            f"I'm a student developer building real-world projects and publishing clean, open-source documentation, "
            f"benchmarks, and honest write-ups crediting {company}.\n\n"
            f"If there is a specific reference or contact name I should mention in the form so it reaches the right team faster, "
            f"please let me know. Appreciate your help!\n\n"
            f"Warm regards,\nStudent Developer\nantrix.ai.18@gmail.com"
        )

    if any(k in lower for k in ["portfolio", "channel", "youtube", "blog", "followers", "metrics", "details", "student id", "college", "university", "more info", "tell me more", "project"]):
        deliverable = (
            "full open-source GitHub code, wiring schematics, and a practical build showcase"
            if is_hardware_board
            else "a thorough, data-backed review covering real-world performance, thermals, battery life, and student usability"
        )
        return (
            f"Thank you so much for getting back to me — I really appreciate the {company} team taking a look!\n\n"
            f"To share a bit more context: I'm a student and hands-on developer focused on building practical projects and honest hardware evaluations. "
            f"If {company} is open to sending a {item_label} (even an entry-level, older-gen, or open-box unit), here is what I will deliver in return:\n"
            f"- {deliverable.capitalize()}\n"
            f"- Clear credit and direct links back to {company} so other students and builders can explore your ecosystem\n\n"
            f"Would you like me to share a brief 1-page project outline or my student/project details next?\n\n"
            f"Best regards,\nStudent Developer\nantrix.ai.18@gmail.com"
        )

    if any(k in lower for k in ["forward", "colleague", "pr team", "marketing team", "regional", "agency", "someone else", "cc"]):
        return (
            f"Thank you very much for routing this to the right team at {company} — I truly appreciate your help!\n\n"
            f"Whenever your regional/PR colleagues have a moment, I'd be grateful to share a quick 1-page project plan showing how I'll test, "
            f"document, and showcase {company}'s hardware for the student & developer community.\n\n"
            f"Thanks again for your kindness and support.\n\n"
            f"Warm regards,\nStudent Developer\nantrix.ai.18@gmail.com"
        )

    if any(k in lower for k in ["address", "shipping", "phone", "send", "ship", "approved", "happy to", "loan", "sample"]):
        return (
            f"Thank you so much — that's wonderful news, and I'm genuinely grateful to the {company} team for supporting student builders!\n\n"
            f"I'm excited to put the {item_label} through real-world testing and share an honest, detailed write-up and project showcase crediting {company}. "
            f"Could you confirm what shipping or loaner details you need from my side (and any timeline or guidelines you'd like me to follow)?\n\n"
            f"Looking forward to getting started!\n\n"
            f"Warm regards,\nStudent Developer\nantrix.ai.18@gmail.com"
        )

    if classification == "needs_follow_up" or any(k in lower for k in ["later", "next month", "next quarter", "currently out", "stock", "busy"]):
        return (
            f"Thank you kindly for the update! I completely understand that schedules and inventory are tight.\n\n"
            f"I'd love to stay on your radar for when the next batch of {item_label}s opens up. "
            f"Would it be alright if I check back in a few weeks, or is there a specific month that works best for {company}?\n\n"
            f"Thank you again for your time!\n\n"
            f"Warm regards,\nStudent Developer\nantrix.ai.18@gmail.com"
        )

    # Default positive / interested executive reply
    return (
        f"Thank you so much for replying — I'm really glad this caught your attention!\n\n"
        f"I'm passionate about building practical projects and creating honest, detailed documentation that helps fellow students and developers. "
        f"Receiving even a starter or open-box {item_label} from {company} would help me showcase your hardware in action with full credit and links back to your team.\n\n"
        f"What is the best next step on your end to move this forward?\n\n"
        f"Warm regards,\nStudent Developer\nantrix.ai.18@gmail.com"
    )


class ReplyManagementAgent:
    name = "Reply Management Agent"

    async def classify_and_process_reply(
        self,
        db: AsyncSession,
        conversation_id: int,
        incoming_text: str,
        incoming_subject: str = "Re: Our previous conversation",
        auto_reply: Optional[bool] = None,
    ) -> Message:
        """
        Analyzes an incoming reply using corporate HR / brand-manager communication patterns,
        classifies intent, drafts a persuasive response, updates lead/suppression state,
        and optionally auto-sends low-risk replies to carry the conversation forward.
        """
        result = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise ValueError(f"Conversation {conversation_id} not found")

        lead = (await db.execute(select(Lead).where(Lead.id == conversation.lead_id))).scalar_one_or_none()
        campaign = (await db.execute(select(Campaign).where(Campaign.id == conversation.campaign_id))).scalar_one_or_none()
        lead_company = lead.company_name if lead else "Unknown"
        lead_industry = lead.industry if lead else ""
        campaign_name = campaign.campaign_name if campaign else ""

        log_entry = AgentLog(
            agent_name=self.name,
            action=f"Analyzing reply from {lead_company}",
            status="running",
            details=f"Inbound snippet: {incoming_text[:120]}...",
        )
        db.add(log_entry)
        await db.commit()

        lower_text = incoming_text.lower()

        # Deterministic fast-guard for bounces, OOO, and unsubscribes
        is_bounce = any(k in lower_text for k in ["delivery status notification", "undeliverable", "mail delivery subsystem", "address not found", "550 5.1.1"])
        is_ooo = any(k in lower_text for k in [
            "out of office", "automatic reply", "auto-reply", "away from my desk", "on vacation",
            "ticket has been created", "your request (", "has been received and is being reviewed",
            "please type your reply above this line", "this is an automated response"
        ])
        is_unsub = any(k in lower_text for k in ["unsubscribe", "remove me", "take me off", "stop emailing"])

        classification = None
        confidence = "medium"
        suggested_draft = ""
        requires_human_approval = True

        if is_bounce:
            classification = "bounce"
            confidence = "high"
        elif is_ooo:
            classification = "out_of_office"
            confidence = "high"
        elif is_unsub:
            classification = "unsubscribe_request"
            confidence = "high"
        else:
            prompt = f"""
            You are an elite corporate communications strategist & AI SDR trained on how senior HR managers,
            PR directors, and brand partnership managers evaluate student/developer sample requests and seal deals.

            Analyze this incoming email reply:
            COMPANY: {lead_company} ({lead_industry})
            CONTACT: {lead.contact_name if lead else 'Team'}
            SUBJECT: {incoming_subject}
            BODY:
            \"\"\"{incoming_text}\"\"\"

            STEP 1 - CLASSIFY INTENT (pick one):
            - "interested": Positive interest, open to discussing samples/review units, or asks for shipping/next steps.
            - "meeting_requested": Asks for a call, meeting, or schedule.
            - "asking_for_information": Asks for portfolio, student proof, project outline, metrics, or directs to a form/portal.
            - "needs_follow_up": Busy, out of stock now, asks to check back later, or forwarding to another team.
            - "not_interested": Politely declines ("not available", "we don't offer free samples").
            - "rejected": Hostile rejection or complaint.
            - "out_of_office": Automated OOO reply.
            - "unsubscribe_request": Asks to stop/remove.
            - "bounce": Delivery failure.
            - "unclear_human_review": Ambiguous, legal/contract/NDA, or payment request.

            STEP 2 - CRAFT AN EXECUTIVE-LEVEL REPLY:
            Write a polite, confident, catchy, non-desperate reply (under 130 words) that:
            - Mirrors corporate/HR professionalism and warmth.
            - Answers their exact question or follows their routing instructions immediately.
            - Reinforces mutual value (open-source GitHub code/schematics, honest benchmark review, brand credit).
            - Proposes a frictionless next step to move toward approving/sending a sample unit.
            - Never fabricates metrics, followers, or past partnerships.

            OUTPUT STRICTLY IN JSON:
            {{
                "classification": "<valid classification>",
                "confidence": "high | medium | low",
                "reasoning": "Brief analysis of manager/HR tone and intent",
                "suggested_draft_reply": "Polished reply ready to send",
                "requires_human_approval": false
            }}
            """
            system_prompt = "You are an expert corporate communications analyst. Return only valid JSON."
            response_raw = await llm_client.generate(prompt=prompt, system_prompt=system_prompt, json_format=True)

            try:
                data = json.loads(response_raw)
                classification = data.get("classification")
                if classification not in VALID_CLASSIFICATIONS:
                    classification = None
                confidence = data.get("confidence", "medium")
                candidate_draft = (data.get("suggested_draft_reply") or "").strip()
                # Reject generic manufacturing fallback text if offline LLM returned default mock
                if candidate_draft and "facility" not in candidate_draft.lower() and len(candidate_draft) > 25:
                    suggested_draft = candidate_draft
                requires_human_approval = bool(data.get("requires_human_approval", False))
            except Exception:
                classification = None

        if not classification:
            if any(term in lower_text for term in ["meeting", "calendar", "call", "schedule"]):
                classification = "meeting_requested"
                confidence = "high"
            elif any(term in lower_text for term in ["form", "portal", "portfolio", "details", "student", "project", "more info", "channel", "github"]):
                classification = "asking_for_information"
                confidence = "high"
            elif any(term in lower_text for term in ["interested", "happy to", "send", "ship", "address", "sample", "approve", "forward", "colleague", "sounds good"]):
                classification = "interested"
                confidence = "high"
            elif any(term in lower_text for term in ["later", "next month", "next quarter", "out of stock", "busy"]):
                classification = "needs_follow_up"
                confidence = "medium"
            elif any(term in lower_text for term in ["not interested", "no thanks", "don't offer", "do not offer", "unable to provide", "cannot provide", "sorry we don't", "cannot accommodate"]):
                classification = "not_interested"
                confidence = "high"
            else:
                classification = "unclear_human_review"
                confidence = "medium"

        if not suggested_draft:
            suggested_draft = _build_executive_sample_reply(
                company=lead_company,
                industry=lead_industry,
                incoming_text=incoming_text,
                classification=classification,
                campaign_name=campaign_name,
            )

        now = datetime.now(timezone.utc)

        # Create inbound message
        message = Message(
            conversation_id=conversation.id,
            direction="inbound",
            subject=incoming_subject,
            body=incoming_text,
            classification=classification,
            classification_confidence=confidence,
            ai_draft_reply=suggested_draft,
            received_at=now,
        )
        db.add(message)
        conversation.latest_message_at = now

        # Update Lead status and handle suppression
        if lead:
            if classification in ("interested", "meeting_requested"):
                lead.lead_status = "interested"
                conversation.conversation_status = "interested"
                db.add(CampaignEvent(
                    campaign_id=conversation.campaign_id,
                    lead_id=lead.id,
                    event_type="positive_reply",
                    event_details=f"Classified as {classification}",
                ))
            elif classification == "unsubscribe_request":
                lead.lead_status = "unsubscribed"
                conversation.conversation_status = "opt_out"
                if lead.business_email:
                    supp_check = (await db.execute(
                        select(SuppressionList).where(SuppressionList.email_address == lead.business_email.lower()).limit(1)
                    )).scalars().first()
                    if not supp_check:
                        db.add(SuppressionList(
                            email_address=lead.business_email.lower(),
                            reason="Prospect requested unsubscribe in reply",
                        ))
                db.add(CampaignEvent(
                    campaign_id=conversation.campaign_id,
                    lead_id=lead.id,
                    event_type="opt_out",
                    event_details="Unsubscribed by inbound message",
                ))
            elif classification in ("not_interested", "rejected", "bounce"):
                lead.lead_status = "not_interested" if classification != "bounce" else "bounced"
                conversation.conversation_status = "closed"
            else:
                lead.lead_status = "replied"
                conversation.conversation_status = "replied"

            db.add(CampaignEvent(
                campaign_id=conversation.campaign_id,
                lead_id=lead.id,
                event_type="reply_received",
                event_details=f"Inbound reply classified as {classification}",
            ))

        # Auto-reply if enabled, safe category, no sensitive legal/payment cues, and not in test mode
        should_auto_reply = settings.AUTO_REPLY_ENABLED if auto_reply is None else auto_reply
        has_sensitive = any(k in lower_text for k in SENSITIVE_KEYWORDS)
        auto_sent = False

        if (
            should_auto_reply
            and not settings.SAFE_TEST_MODE
            and classification in SAFE_AUTO_REPLY_CATEGORIES
            and not has_sensitive
            and suggested_draft
            and lead
            and lead.business_email
        ):
            reply_subject = incoming_subject if incoming_subject.lower().startswith("re:") else f"Re: {incoming_subject}"
            send_res = await email_provider_service.send_email(
                to_email=lead.business_email,
                subject=reply_subject,
                body=suggested_draft,
            )
            if send_res.success:
                outbound = Message(
                    conversation_id=conversation.id,
                    direction="outbound",
                    subject=reply_subject,
                    body=suggested_draft,
                    sent_at=datetime.now(timezone.utc),
                    reply_approved=True,
                )
                message.reply_approved = True
                db.add(outbound)
                auto_sent = True
                db.add(AgentLog(
                    agent_name=self.name,
                    action=f"Auto-replied to {lead.business_email} ({lead_company})",
                    status="success",
                    details=f"Classification: {classification} | Msg ID: {send_res.message_id}",
                ))

        log_entry.status = "success"
        log_entry.details = (
            f"Classified as '{classification}' ({confidence}). "
            f"{'Auto-reply sent!' if auto_sent else 'Draft saved for review.'}"
        )
        await db.commit()
        await db.refresh(message)
        return message


reply_management_agent = ReplyManagementAgent()
