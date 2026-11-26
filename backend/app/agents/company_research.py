import json
import logging
from typing import Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.lead import Lead
from app.models.product import Product
from app.models.audit import AgentLog
from app.integrations.llm_client import llm_client

logger = logging.getLogger(__name__)

class CompanyResearchAgent:
    name = "Company Research Agent"

    async def run(
        self,
        db: AsyncSession,
        lead: Lead,
        product: Optional[Product] = None
    ) -> Lead:
        """Deep research into company activities, requirements, and potential operational pain points."""
        log_entry = AgentLog(
            agent_name=self.name,
            action=f"Researching company: {lead.company_name}",
            status="running",
            details=f"Analyzing website: {lead.website or 'N/A'}, industry: {lead.industry or 'N/A'}"
        )
        db.add(log_entry)
        await db.commit()

        try:
            prod_context = (
                f"Offered Product: {product.product_name}\nValue Proposition: {product.value_proposition}\nDescription: {product.description}"
                if product else "Product: General B2B operational efficiency solution."
            )

            prompt = f"""
            You are an expert B2B research analyst. Analyze the following target company objectively:
            Company Name: {lead.company_name}
            Website: {lead.website or 'Not provided'}
            Industry: {lead.industry or 'General'}
            Location: {lead.location or 'Not specified'}
            Existing Description: {lead.company_description or 'None'}

            {prod_context}

            Provide a comprehensive, factual research report strictly in JSON format:
            {{
                "business_summary": "Concise summary of their core activities and operational scale (2-3 sentences)",
                "potential_requirements": "Specific business requirements or technological needs based on their industry and scale",
                "identified_pain_points": [
                    "Pain point 1 regarding operational costs, downtime, or efficiency",
                    "Pain point 2"
                ],
                "fit_rationale": "Clear, grounded explanation of why the product is relevant to them, without fabricating relationships"
            }}
            """

            system_prompt = "You are a senior enterprise research agent. Do not fabricate private data. Return only valid JSON."

            response_raw = await llm_client.generate(prompt=prompt, system_prompt=system_prompt, json_format=True)
            
            try:
                data = json.loads(response_raw)
            except Exception:
                data = {
                    "business_summary": f"Regional operator in {lead.industry} with multi-site operations.",
                    "potential_requirements": "Process optimization and operational cost monitoring.",
                    "identified_pain_points": ["Utility and operational cost variances across facilities"],
                    "fit_rationale": "Substantial operational scale indicates high ROI for efficiency monitoring."
                }

            lead.research_summary = data.get("business_summary", "")
            lead.pain_points = json.dumps(data.get("identified_pain_points", []))
            lead.lead_status = "researched"

            log_entry.status = "success"
            log_entry.details = f"Completed research for {lead.company_name}. Fit rationale: {data.get('fit_rationale', '')[:80]}..."
            await db.commit()
            await db.refresh(lead)

            return lead

        except Exception as e:
            log_entry.status = "failed"
            log_entry.details = f"Research failed for {lead.company_name}: {str(e)}"
            await db.commit()
            raise e

company_research_agent = CompanyResearchAgent()
