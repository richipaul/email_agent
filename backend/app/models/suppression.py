from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime
from app.database import Base

class SuppressionList(Base):
    __tablename__ = "suppression_list"

    id = Column(Integer, primary_key=True, index=True)
    email_address = Column(String(255), unique=True, index=True, nullable=False)
    reason = Column(String(100), default="unsubscribe", nullable=False) # unsubscribe, bounce, manual_block, negative_reply
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
