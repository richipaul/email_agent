import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.lead import Lead
from app.models.audit import AgentLog
from app.integrations.search_provider import search_provider

logger = logging.getLogger(__name__)

class LeadDiscoveryAgent:
    name = "Lead Discovery Agent"

    async def run(
        self,
        db: AsyncSession,
        query: str,
        industry: Optional[str] = None,
        location: Optional[str] = None,
        target_role: Optional[str] = None,
        max_results: int = 10
    ) -> List[Lead]:
        """Discovers new business prospects, filters duplicates, and stores records in SQLite."""
        log_entry = AgentLog(
            agent_name=self.name,
            action=f"Discovering leads for query: '{query}'",
            status="running",
            details=f"Targeting industry: {industry}, location: {location}, limit: {max_results}"
        )
        db.add(log_entry)
        await db.commit()

        try:
            raw_candidates = await search_provider.discover_companies(
                query=query,
                industry=industry,
                location=location,
                max_results=max_results
            )

            new_leads: List[Lead] = []
            all_leads: List[Lead] = []
            for item in raw_candidates:
                # Deduplication check by company_name or business_email
                query_filter = select(Lead).where(
                    (Lead.company_name == item["company_name"]) |
                    ((Lead.business_email == item["business_email"]) & (Lead.business_email.isnot(None)))
                )
                existing = (await db.execute(query_filter.limit(1))).scalars().first()
                if existing:
                    all_leads.append(existing)
                    continue

                lead = Lead(
                    company_name=item["company_name"],
                    website=item.get("website"),
                    industry=item.get("industry"),
                    location=item.get("location"),
                    company_description=item.get("company_description"),
                    business_email=item.get("business_email"),
                    contact_name=item.get("contact_name"),
                    contact_role=item.get("contact_role") or target_role,
                    source_url=item.get("source_url"),
                    lead_status="discovered"
                )
                db.add(lead)
                new_leads.append(lead)
                all_leads.append(lead)

            if new_leads:
                await db.commit()
                for lead in new_leads:
                    await db.refresh(lead)

            log_entry.status = "success"
            log_entry.details = f"Discovered {len(raw_candidates)} prospects; {len(new_leads)} new leads saved, {len(all_leads) - len(new_leads)} existing."
            await db.commit()

            return all_leads

        except Exception as e:
            log_entry.status = "failed"
            log_entry.details = f"Error during discovery: {str(e)}"
            await db.commit()
            raise e

lead_discovery_agent = LeadDiscoveryAgent()
