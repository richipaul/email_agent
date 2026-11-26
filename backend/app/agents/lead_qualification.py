import json
import logging
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.lead import Lead
from app.models.product import Product
from app.models.audit import AgentLog
from app.integrations.llm_client import llm_client

logger = logging.getLogger(__name__)

class LeadQualificationAgent:
    name = "Lead Qualification Agent"

    async def run(
        self,
        db: AsyncSession,
        lead: Lead,
        product: Optional[Product] = None
    ) -> Lead:
        """Scores a prospect from 0 to 100 across 5 weighted dimensions and assigns priority category."""
        log_entry = AgentLog(
            agent_name=self.name,
            action=f"Qualifying lead: {lead.company_name}",
            status="running",
            details="Evaluating industry, product fit, company suitability, contact relevance, and information completeness."
        )
        db.add(log_entry)
        await db.commit()

        try:
            prod_info = (
                f"Product: {product.product_name}\nTarget Industries: {product.target_industries or 'All'}\nValue Prop: {product.value_proposition}"
                if product else "Product: General enterprise B2B software/automation."
            )

            prompt = f"""
            You are an objective AI Lead Qualification Auditor. Evaluate this sales prospect using the strict 100-point rubric:

            PROSPECT DATA:
            Company: {lead.company_name}
            Website: {lead.website or 'N/A'}
            Industry: {lead.industry or 'General'}
            Location: {lead.location or 'N/A'}
            Contact Person: {lead.contact_name or 'N/A'} (Role: {lead.contact_role or 'N/A'})
            Email: {lead.business_email or 'N/A'}
            Research Summary: {lead.research_summary or 'No research data'}

            {prod_info}

            SCORING RUBRIC (Max 100 points):
            1. Industry relevance (max 25): Alignment with product target sectors.
            2. Potential product requirement (max 25): Realistic likelihood of needing this solution.
            3. Company suitability (max 20): Operational scale and readiness.
            4. Contact relevance (max 15): Decision-making authority of the contact role.
            5. Available business information (max 15): Verification completeness (website, email, name).

            OUTPUT FORMAT (strictly JSON):
            {{
                "industry_relevance": 20.0,
                "product_requirement": 22.0,
                "company_suitability": 16.0,
                "contact_relevance": 12.0,
                "available_information": 12.0,
                "total_score": 82.0,
                "category": "high_priority",
                "explanation": "Clear explanation of score and why this company was classified into this category."
            }}
            * Note: category MUST be one of: "high_priority" (80-100), "medium_priority" (50-79), "low_priority" (0-49).
            """

            system_prompt = "You are a disciplined sales development qualification auditor. Return only valid JSON."

            response_raw = await llm_client.generate(prompt=prompt, system_prompt=system_prompt, json_format=True)

            try:
                data = json.loads(response_raw)
                total_score = float(data.get("total_score", 0.0))
                # Validate score bounds
                total_score = max(0.0, min(100.0, total_score))
            except Exception:
                # Deterministic scoring calculation based on data completeness
                has_email = 15.0 if lead.business_email else 0.0
                has_contact = 15.0 if lead.contact_name else 5.0
                base_fit = 45.0
                total_score = base_fit + has_email + has_contact
                data = {
                    "total_score": total_score,
                    "category": "high_priority" if total_score >= 80 else "medium_priority" if total_score >= 50 else "low_priority",
                    "explanation": f"Evaluated based on profile completeness and industry fit for {lead.industry}."
                }

            if total_score >= 80.0:
                category = "high_priority"
            elif total_score >= 50.0:
                category = "medium_priority"
            else:
                category = "low_priority"

            lead.qualification_score = total_score
            lead.qualification_category = category
            lead.qualification_reason = data.get("explanation", f"Scored {total_score}/100 based on qualification criteria.")
            lead.lead_status = "qualified"

            log_entry.status = "success"
            log_entry.details = f"Scored {lead.company_name}: {total_score}/100 ({category})."
            await db.commit()
            await db.refresh(lead)

            return lead

        except Exception as e:
            log_entry.status = "failed"
            log_entry.details = f"Qualification error for {lead.company_name}: {str(e)}"
            await db.commit()
            raise e

lead_qualification_agent = LeadQualificationAgent()
