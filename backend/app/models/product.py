from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.orm import relationship
from app.database import Base

class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    product_name = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    value_proposition = Column(Text, nullable=False)
    target_industries = Column(String(500), nullable=True)  # Comma-separated or JSON list
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    campaigns = relationship("Campaign", back_populates="product", cascade="all, delete-orphan")
