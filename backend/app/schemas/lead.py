from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict

class LeadBase(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=255)
    website: Optional[str] = None
    industry: Optional[str] = None
    location: Optional[str] = None
    company_description: Optional[str] = None
    business_email: Optional[str] = None
    contact_name: Optional[str] = None
    contact_role: Optional[str] = None
    source_url: Optional[str] = None

class LeadCreate(LeadBase):
    qualification_score: Optional[float] = 0.0
    qualification_category: Optional[str] = "unqualified"
    qualification_reason: Optional[str] = None
    research_summary: Optional[str] = None
    pain_points: Optional[str] = None
    lead_status: Optional[str] = "discovered"

class LeadUpdate(BaseModel):
    company_name: Optional[str] = None
    website: Optional[str] = None
    industry: Optional[str] = None
    location: Optional[str] = None
    company_description: Optional[str] = None
    business_email: Optional[str] = None
    contact_name: Optional[str] = None
    contact_role: Optional[str] = None
    qualification_score: Optional[float] = None
    qualification_category: Optional[str] = None
    qualification_reason: Optional[str] = None
    research_summary: Optional[str] = None
    pain_points: Optional[str] = None
    lead_status: Optional[str] = None

class LeadResponse(LeadBase):
    id: int
    qualification_score: float
    qualification_category: str
    qualification_reason: Optional[str] = None
    research_summary: Optional[str] = None
    pain_points: Optional[str] = None
    lead_status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

class LeadDiscoveryRequest(BaseModel):
    query: str = Field(..., min_length=3, description="Natural language prompt describing target companies")
    industry: Optional[str] = None
    location: Optional[str] = None
    target_role: Optional[str] = None
    max_results: int = Field(default=10, ge=1, le=50)

class LeadScoreRequest(BaseModel):
    lead_id: int
    product_id: Optional[int] = None
