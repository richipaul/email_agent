from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Float, DateTime, Index
from sqlalchemy.orm import relationship
from app.database import Base

class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    company_name = Column(String(255), nullable=False, index=True)
    website = Column(String(255), nullable=True)
    industry = Column(String(150), nullable=True, index=True)
    location = Column(String(200), nullable=True)
    company_description = Column(Text, nullable=True)
    business_email = Column(String(255), nullable=True, index=True)
    contact_name = Column(String(150), nullable=True)
    contact_role = Column(String(150), nullable=True)
    source_url = Column(String(500), nullable=True)
    
    # Qualification
    qualification_score = Column(Float, default=0.0, nullable=False, index=True)
    qualification_category = Column(String(50), default="unqualified", nullable=False) # high_priority, medium_priority, low_priority
    qualification_reason = Column(Text, nullable=True)
    
    # Research
    research_summary = Column(Text, nullable=True)
    pain_points = Column(Text, nullable=True)
    
    # Status
    lead_status = Column(String(50), default="discovered", nullable=False, index=True)
    
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    emails = relationship("Email", back_populates="lead", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="lead", cascade="all, delete-orphan")
    campaign_events = relationship("CampaignEvent", back_populates="lead", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_lead_company_email", "company_name", "business_email"),
    )
