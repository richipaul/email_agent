from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict

class MessageBase(BaseModel):
    direction: str = Field(..., description="inbound | outbound")
    subject: str
    body: str
    classification: Optional[str] = None
    classification_confidence: Optional[str] = None
    ai_draft_reply: Optional[str] = None
    reply_approved: bool = False

class MessageCreate(MessageBase):
    conversation_id: int
    sent_at: Optional[datetime] = None
    received_at: Optional[datetime] = None

class MessageResponse(MessageBase):
    id: int
    conversation_id: int
    sent_at: Optional[datetime] = None
    received_at: Optional[datetime] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class ConversationResponse(BaseModel):
    id: int
    lead_id: int
    campaign_id: int
    conversation_status: str
    latest_message_at: datetime
    created_at: datetime
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    business_email: Optional[str] = None
    messages: List[MessageResponse] = []
    model_config = ConfigDict(from_attributes=True)

class SendReplyRequest(BaseModel):
    body: str = Field(..., min_length=1)
    subject: Optional[str] = None

class ClassifyRequest(BaseModel):
    message_text: str
