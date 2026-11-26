from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Boolean, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, index=True)
    campaign_name = Column(String(200), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    target_description = Column(Text, nullable=False)
    daily_limit = Column(Integer, default=20, nullable=False)
    campaign_status = Column(String(50), default="draft", nullable=False, index=True) # draft, pending_approval, approved, active, paused, stopped, completed
    test_mode = Column(Boolean, default=True, nullable=False)
    min_qualification_score = Column(Float, default=50.0, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    product = relationship("Product", back_populates="campaigns")
    emails = relationship("Email", back_populates="campaign", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="campaign", cascade="all, delete-orphan")
    campaign_events = relationship("CampaignEvent", back_populates="campaign", cascade="all, delete-orphan")
