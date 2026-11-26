from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, and_, desc
from app.database import get_db
from app.models.lead import Lead
from app.models.product import Product
from app.schemas.lead import LeadCreate, LeadUpdate, LeadResponse, LeadDiscoveryRequest
from app.agents.lead_discovery import lead_discovery_agent
from app.agents.company_research import company_research_agent
from app.agents.lead_qualification import lead_qualification_agent
from app.agents.orchestrator import central_orchestrator
from app.integrations.search_provider import search_provider

router = APIRouter(prefix="/api/leads", tags=["Leads"])

@router.get("", response_model=List[LeadResponse])
async def list_leads(
    search: Optional[str] = None,
    industry: Optional[str] = None,
    lead_status: Optional[str] = None,
    min_score: Optional[float] = None,
    limit: int = Query(default=100, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db)
):
    query = select(Lead)
    conditions = []

    if search:
        search_filter = or_(
            Lead.company_name.ilike(f"%{search}%"),
            Lead.business_email.ilike(f"%{search}%"),
            Lead.contact_name.ilike(f"%{search}%"),
            Lead.location.ilike(f"%{search}%")
        )
        conditions.append(search_filter)

    if industry and industry != "All":
        conditions.append(Lead.industry.ilike(f"%{industry}%"))

    if lead_status and lead_status != "All":
        conditions.append(Lead.lead_status == lead_status)

    if min_score is not None:
        conditions.append(Lead.qualification_score >= min_score)

    if conditions:
        query = query.where(and_(*conditions))

    query = query.order_by(desc(Lead.created_at)).limit(limit).offset(offset)
    result = await db.execute(query)
    return result.scalars().all()

@router.get("/{lead_id}", response_model=LeadResponse)
async def get_lead(lead_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Lead).where(Lead.id == lead_id))
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead

@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
async def create_lead(payload: LeadCreate, db: AsyncSession = Depends(get_db)):
    lead = Lead(**payload.model_dump())
    db.add(lead)
    await db.commit()
    await db.refresh(lead)
    return lead

@router.put("/{lead_id}", response_model=LeadResponse)
async def update_lead(lead_id: int, payload: LeadUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Lead).where(Lead.id == lead_id))
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(lead, field, value)

    await db.commit()
    await db.refresh(lead)
    return lead

@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(lead_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Lead).where(Lead.id == lead_id))
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    await db.delete(lead)
    await db.commit()
    return None

@router.post("/discover")
async def trigger_discovery(payload: LeadDiscoveryRequest, db: AsyncSession = Depends(get_db)):
    """Triggers the Lead Discovery pipeline."""
    discovered = await lead_discovery_agent.run(
        db=db,
        query=payload.query,
        industry=payload.industry,
        location=payload.location,
        target_role=payload.target_role,
        max_results=payload.max_results
    )
    return {
        "status": "success",
        "discovered_count": len(discovered),
        "leads": [LeadResponse.model_validate(l) for l in discovered]
    }

@router.post("/import")
async def import_leads_csv(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    """Upload and import leads from a CSV file."""
    if not file.filename.endswith((".csv", ".txt")):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted.")

    content = await file.read()
    parsed_leads = search_provider.parse_csv_leads(content)

    saved_count = 0
    for item in parsed_leads:
        existing = (await db.execute(
            select(Lead).where(Lead.company_name == item["company_name"]).limit(1)
        )).scalars().first()

        if not existing:
            lead = Lead(**item)
            db.add(lead)
            saved_count += 1

    await db.commit()
    return {
        "status": "success",
        "total_parsed": len(parsed_leads),
        "imported_count": saved_count
    }

@router.get("/export/csv")
async def export_leads_csv(db: AsyncSession = Depends(get_db)):
    """Export all leads as a downloadable CSV."""
    result = await db.execute(select(Lead).order_by(desc(Lead.created_at)))
    leads = result.scalars().all()
    csv_data = search_provider.export_leads_csv(leads)

    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=prospectai_leads.csv"}
    )

@router.post("/{lead_id}/research", response_model=LeadResponse)
async def research_lead(lead_id: int, product_id: Optional[int] = None, db: AsyncSession = Depends(get_db)):
    """Manually triggers Company Research Agent on a specific lead."""
    lead = (await db.execute(select(Lead).where(Lead.id == lead_id))).scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    product = None
    if product_id:
        product = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()

    researched = await company_research_agent.run(db=db, lead=lead, product=product)
    return researched

@router.post("/{lead_id}/qualify", response_model=LeadResponse)
async def qualify_lead(lead_id: int, product_id: Optional[int] = None, db: AsyncSession = Depends(get_db)):
    """Manually triggers Lead Qualification Agent (0-100 scoring) on a lead."""
    lead = (await db.execute(select(Lead).where(Lead.id == lead_id))).scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    product = None
    if product_id:
        product = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()

    qualified = await lead_qualification_agent.run(db=db, lead=lead, product=product)
    return qualified
