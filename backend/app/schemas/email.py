from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict

class EmailBase(BaseModel):
    lead_id: int
    campaign_id: int
    subject: str = Field(..., min_length=1, max_length=300)
    body: str = Field(..., min_length=5)
    email_type: str = "initial_outreach"
    sending_status: str = "draft"

class EmailCreate(EmailBase):
    pass

class EmailUpdate(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None
    sending_status: Optional[str] = None

class EmailResponse(EmailBase):
    id: int
    provider_message_id: Optional[str] = None
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None
    created_at: datetime
    company_name: Optional[str] = None
    recipient_email: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

class GenerateEmailRequest(BaseModel):
    lead_id: int
    campaign_id: int
    email_type: Optional[str] = "initial_outreach"
