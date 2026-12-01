import json
import logging
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.lead import Lead
from app.models.product import Product
from app.models.campaign import Campaign
from app.models.email import Email
from app.models.audit import AgentLog
from app.integrations.llm_client import llm_client

logger = logging.getLogger(__name__)

class EmailGenerationAgent:
    name = "Email Generation Agent"

    async def run(
        self,
        db: AsyncSession,
        lead: Lead,
        campaign: Campaign,
        product: Product,
        email_type: str = "initial_outreach"
    ) -> Email:
        """Crafts a bespoke, personalized cold outreach email or follow-up based on company research."""
        log_entry = AgentLog(
            agent_name=self.name,
            action=f"Generating {email_type} email for {lead.company_name}",
            status="running",
            details=f"Campaign: {campaign.campaign_name}, Recipient: {lead.contact_name or lead.company_name}"
        )
        db.add(log_entry)
        await db.commit()

        try:
            prompt = f"""
            You are a top 1% executive enterprise copywriter. Draft a high-converting, deeply personalized business outreach email.

            RECIPIENT & COMPANY CONTEXT:
            Company: {lead.company_name}
            Recipient: {lead.contact_name or 'Facility Director'} ({lead.contact_role or 'Operations'})
            Industry: {lead.industry or 'General'}
            Location: {lead.location or 'Regional'}
            Research Dossier: {lead.research_summary or 'Multi-site operational facility.'}
            Identified Pain Points: {lead.pain_points or 'Operational overhead and efficiency variances.'}

            PRODUCT OFFERING:
            Product Name: {product.product_name}
            Value Proposition: {product.value_proposition}
            Overview: {product.description}
            Campaign Objective: {campaign.target_description}
            Email Type: {email_type}

            STRICT COMPLIANCE RULES:
            1. Keep it concise (under 130 words).
            2. Never use generic spam phrases like 'Hope this email finds you well' or 'Are you the right person?'.
            3. Address a concrete operational pain point identified in their research.
            4. Low friction Call-to-Action (e.g. asking for a 10-minute exploratory chat or sharing a brief teardown).
            5. NEVER fabricate previous partnerships, client quotes, or fake case studies.
            6. Include an opt-out mention politely at the end: 'P.S. If this is not relevant to your current priorities, reply with stop and I will not follow up.'

            OUTPUT FORMAT (strictly JSON):
            {{
                "subject": "Punchy, relevant subject line (max 9 words, no spam triggers)",
                "body": "Complete email body including greeting, personalized hook, value proposition, CTA, and sign-off."
            }}
            """

            system_prompt = "You are a professional B2B email generation agent. Return only valid JSON."

            response_raw = await llm_client.generate(prompt=prompt, system_prompt=system_prompt, json_format=True)

            try:
                data = json.loads(response_raw)
                subject = data.get("subject", "")
                body = data.get("body", "")
            except Exception:
                subject = ""
                body = ""

            # Ensure fallback uses the actual product/campaign context rather than hardcoded manufacturing copy
            is_generic_fallback = (
                not body
                or len(body.strip()) < 10
                or ("facility" in body.lower() and "facility" not in product.description.lower())
                or ("reducing facility operating overhead" in subject.lower() and "facility" not in product.description.lower())
            )
            if is_generic_fallback:
                contact = lead.contact_name or f"{lead.company_name} Team"
                is_richi_web_pitch = "richi paul" in product.product_name.lower() or "website" in product.product_name.lower()
                is_reviewer_pitch = "review" in product.product_name.lower() or "sample" in campaign.target_description.lower()
                if is_richi_web_pitch:
                    subject = f"Free 2-min website + WhatsApp AI idea for {lead.company_name}"
                    body = (
                        f"Hi {contact},\n\n"
                        f"I came across {lead.company_name} in {lead.location or 'your area'} — quick question: when customers message you on WhatsApp or visit your site after hours, do you have an automated way to reply and book them?\n\n"
                        f"I'm Richi Paul, an independent website developer and AI automation builder. I build fast, modern websites and 24/7 AI assistants that automatically answer WhatsApp/customer questions and capture bookings when you're busy or closed.\n\n"
                        f"I'd love to send over a free 2-minute concept/demo tailored specifically for {lead.company_name} — want me to share it?\n\n"
                        f"Best regards,\n"
                        f"Richi Paul\n"
                        f"Website Developer | AI Automation Builder\n"
                        f"Email: antrix.ai.18@gmail.com\n\n"
                        f"P.S. If this isn't a priority right now, reply 'unsubscribe' and I won't follow up."
                    )
                elif is_reviewer_pitch:
                    is_dealer = lead.industry and "dealer" in lead.industry.lower()
                    subject = f"Student Tech Reviewer Inquiry: Laptop Review / Sample Unit — {lead.company_name}"
                    if is_dealer:
                        body = (
                            f"Hello {contact},\n\n"
                            f"I am a student and aspiring tech developer/reviewer based in India building a hands-on hardware review portfolio "
                            f"focused on laptops for students, programmers, and everyday productivity.\n\n"
                            f"I am reaching out to ask if {lead.company_name} offers any sample, demo, open-box, or short-term loaner laptop unit "
                            f"that I could test and review. In return, I will publish an honest, detailed evaluation covering build quality, "
                            f"battery life, thermals, and real-world student performance with clear credit and links to your store.\n\n"
                            f"Thank you for your time and consideration.\n\n"
                            f"Best regards,\nStudent Tech Reviewer\n\n"
                            f"P.S. If this is not relevant, reply 'unsubscribe' and I will not follow up."
                        )
                    else:
                        body = (
                            f"Hello {contact},\n\n"
                            f"I am a student and tech enthusiast focusing on software development, AI tools, and practical hardware evaluations for students. "
                            f"I am reaching out to respectfully ask if {lead.company_name} has a review sample or loaner unit program for an entry-level or mid-range laptop.\n\n"
                            f"In return, I will publish a thorough, honest review covering battery life, thermals, coding/study workloads, and build quality. "
                            f"If seeding is handled by a regional PR team or campus program in India, I would be grateful if you could point me to the right contact.\n\n"
                            f"Thank you for your time and support.\n\n"
                            f"Best regards,\nStudent Tech Reviewer\n\n"
                            f"P.S. If this is not relevant, reply 'unsubscribe' and I will not follow up."
                        )
                else:
                    subject = subject or f"Quick question for {lead.company_name}"
                    body = (
                        f"Hi {contact},\n\n"
                        f"I've been following {lead.company_name} in {lead.location or 'your region'} ({lead.industry or 'your industry'}).\n\n"
                        f"{product.description}\n\n"
                        f"Key value: {product.value_proposition}\n\n"
                        f"Would you be open to connecting briefly next week?\n\n"
                        f"Best regards,\nProspectAI Team\n\n"
                        f"P.S. If this is not relevant to your current priorities, reply 'stop' and I will not follow up."
                    )

            email_record = Email(
                lead_id=lead.id,
                campaign_id=campaign.id,
                subject=subject,
                body=body,
                email_type=email_type,
                sending_status="pending_approval" # Mandatory human approval gate
            )
            db.add(email_record)
            lead.lead_status = "email_generated"

            log_entry.status = "success"
            log_entry.details = f"Generated email draft for {lead.company_name}. Subject: '{subject}'"
            await db.commit()
            await db.refresh(email_record)

            return email_record

        except Exception as e:
            log_entry.status = "failed"
            log_entry.details = f"Email generation failed for {lead.company_name}: {str(e)}"
            await db.commit()
            raise e

email_generation_agent = EmailGenerationAgent()
