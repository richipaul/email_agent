from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.product import ProductResponse

class CampaignBase(BaseModel):
    campaign_name: str = Field(..., min_length=2, max_length=200)
    product_id: int
    target_description: str = Field(..., min_length=5)
    daily_limit: int = Field(default=20, ge=1, le=500)
    test_mode: bool = True
    min_qualification_score: float = Field(default=50.0, ge=0.0, le=100.0)

class CampaignCreate(CampaignBase):
    pass

class CampaignUpdate(BaseModel):
    campaign_name: Optional[str] = None
    target_description: Optional[str] = None
    daily_limit: Optional[int] = None
    campaign_status: Optional[str] = None
    test_mode: Optional[bool] = None
    min_qualification_score: Optional[float] = None

class CampaignResponse(CampaignBase):
    id: int
    campaign_status: str
    created_at: datetime
    product: Optional[ProductResponse] = None
    total_leads: Optional[int] = 0
    sent_count: Optional[int] = 0
    model_config = ConfigDict(from_attributes=True)

class CampaignActionRequest(BaseModel):
    action: str = Field(..., description="start | pause | stop | approve")
