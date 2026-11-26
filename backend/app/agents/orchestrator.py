import logging
from typing import TypedDict, List, Dict, Any, Optional
from langgraph.graph import StateGraph, END
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.lead import Lead
from app.models.product import Product
from app.models.campaign import Campaign
from app.models.audit import AgentLog
from app.agents.lead_discovery import lead_discovery_agent
from app.agents.company_research import company_research_agent
from app.agents.lead_qualification import lead_qualification_agent
from app.agents.email_generation import email_generation_agent

logger = logging.getLogger(__name__)

class OrchestratorState(TypedDict, total=False):
    db: AsyncSession
    query: str
    industry: Optional[str]
    location: Optional[str]
    target_role: Optional[str]
    max_results: int
    product_id: Optional[int]
    campaign_id: Optional[int]
    discovered_leads: List[Lead]
    qualified_leads: List[Lead]
    generated_emails: List[Any]
    current_step: str
    error: Optional[str]

class CentralOrchestrator:
    """Coordinates specialized agents through a deterministic, auditable LangGraph state machine."""

    def __init__(self):
        self.workflow = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(OrchestratorState)

        # Register Agent Nodes
        builder.add_node("discover_leads", self._node_discover)
        builder.add_node("research_leads", self._node_research)
        builder.add_node("qualify_leads", self._node_qualify)
        builder.add_node("generate_outreach", self._node_generate)

        # Define Edges / Transitions
        builder.set_entry_point("discover_leads")
        builder.add_edge("discover_leads", "research_leads")
        builder.add_edge("research_leads", "qualify_leads")
        builder.add_edge("qualify_leads", "generate_outreach")
        builder.add_edge("generate_outreach", END)

        return builder.compile()

    async def _node_discover(self, state: OrchestratorState) -> Dict[str, Any]:
        db = state["db"]
        leads = await lead_discovery_agent.run(
            db=db,
            query=state.get("query", "B2B Companies"),
            industry=state.get("industry"),
            location=state.get("location"),
            target_role=state.get("target_role"),
            max_results=state.get("max_results", 5)
        )
        return {"discovered_leads": leads, "current_step": "discovered"}

    async def _node_research(self, state: OrchestratorState) -> Dict[str, Any]:
        db = state["db"]
        leads = state.get("discovered_leads", [])
        product_id = state.get("product_id")
        product = None
        if product_id:
            from sqlalchemy import select
            product = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()

        researched = []
        for lead in leads:
            res_lead = await company_research_agent.run(db=db, lead=lead, product=product)
            researched.append(res_lead)

        return {"discovered_leads": researched, "current_step": "researched"}

    async def _node_qualify(self, state: OrchestratorState) -> Dict[str, Any]:
        db = state["db"]
        leads = state.get("discovered_leads", [])
        product_id = state.get("product_id")
        product = None
        if product_id:
            from sqlalchemy import select
            product = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()

        qualified = []
        for lead in leads:
            q_lead = await lead_qualification_agent.run(db=db, lead=lead, product=product)
            if q_lead.qualification_score >= 50.0:
                qualified.append(q_lead)

        return {"qualified_leads": qualified, "current_step": "qualified"}

    async def _node_generate(self, state: OrchestratorState) -> Dict[str, Any]:
        db = state["db"]
        campaign_id = state.get("campaign_id")
        if not campaign_id:
            return {"generated_emails": [], "current_step": "completed"}

        from sqlalchemy import select
        campaign = (await db.execute(select(Campaign).where(Campaign.id == campaign_id))).scalar_one_or_none()
        if not campaign:
            return {"generated_emails": [], "current_step": "completed"}

        product = (await db.execute(select(Product).where(Product.id == campaign.product_id))).scalar_one_or_none()
        if not product:
            return {"generated_emails": [], "current_step": "completed"}

        emails = []
        for lead in state.get("qualified_leads", []):
            draft = await email_generation_agent.run(
                db=db,
                lead=lead,
                campaign=campaign,
                product=product,
                email_type="initial_outreach"
            )
            emails.append(draft)

        return {"generated_emails": emails, "current_step": "completed"}

    async def execute_discovery_pipeline(
        self,
        db: AsyncSession,
        query: str,
        industry: Optional[str] = None,
        location: Optional[str] = None,
        target_role: Optional[str] = None,
        max_results: int = 5,
        product_id: Optional[int] = None,
        campaign_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Runs the LangGraph pipeline from discovery through research and qualification."""
        initial_state: OrchestratorState = {
            "db": db,
            "query": query,
            "industry": industry,
            "location": location,
            "target_role": target_role,
            "max_results": max_results,
            "product_id": product_id,
            "campaign_id": campaign_id,
            "discovered_leads": [],
            "qualified_leads": [],
            "generated_emails": [],
            "current_step": "start"
        }

        final_state = await self.workflow.ainvoke(initial_state)

        # Log completion
        db.add(AgentLog(
            agent_name="Central AI Orchestrator",
            action="Executed end-to-end prospecting pipeline",
            status="success",
            details=f"Discovered: {len(final_state.get('discovered_leads', []))}, Qualified: {len(final_state.get('qualified_leads', []))}, Drafts: {len(final_state.get('generated_emails', []))}"
        ))
        await db.commit()

        return {
            "status": "success",
            "discovered_count": len(final_state.get("discovered_leads", [])),
            "qualified_count": len(final_state.get("qualified_leads", [])),
            "generated_emails_count": len(final_state.get("generated_emails", []))
        }

central_orchestrator = CentralOrchestrator()
