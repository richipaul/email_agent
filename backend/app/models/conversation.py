from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from app.database import Base

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_status = Column(String(50), default="open", nullable=False, index=True) # open, replied, interested, meeting_requested, closed, opt_out
    latest_message_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    lead = relationship("Lead", back_populates="conversations")
    campaign = relationship("Campaign", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    direction = Column(String(20), nullable=False) # inbound | outbound
    subject = Column(String(300), nullable=False)
    body = Column(Text, nullable=False)
    classification = Column(String(50), nullable=True, index=True) 
    # Classifications: interested, meeting_requested, asking_for_info, needs_follow_up, 
    # not_interested, rejected, out_of_office, unsubscribe_request, bounce, unclear_human_review
    classification_confidence = Column(String(20), nullable=True)
    ai_draft_reply = Column(Text, nullable=True)
    reply_approved = Column(Boolean, default=False, nullable=False)
    sent_at = Column(DateTime, nullable=True)
    received_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    conversation = relationship("Conversation", back_populates="messages")
