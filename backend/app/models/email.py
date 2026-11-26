from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from app.database import Base

class Email(Base):
    __tablename__ = "emails"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    subject = Column(String(300), nullable=False)
    body = Column(Text, nullable=False)
    email_type = Column(String(50), default="initial_outreach", nullable=False) # initial_outreach, follow_up_1, follow_up_2
    sending_status = Column(String(50), default="draft", nullable=False, index=True) # draft, pending_approval, approved, sent, failed, rejected, bounced
    provider_message_id = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    lead = relationship("Lead", back_populates="emails")
    campaign = relationship("Campaign", back_populates="emails")

    __table_args__ = (
        Index("idx_email_lead_campaign", "lead_id", "campaign_id"),
    )
