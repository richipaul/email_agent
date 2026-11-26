from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict

class ProductBase(BaseModel):
    product_name: str = Field(..., min_length=2, max_length=200)
    description: str = Field(..., min_length=5)
    value_proposition: str = Field(..., min_length=5)
    target_industries: Optional[str] = None

class ProductCreate(ProductBase):
    pass

class ProductUpdate(BaseModel):
    product_name: Optional[str] = None
    description: Optional[str] = None
    value_proposition: Optional[str] = None
    target_industries: Optional[str] = None

class ProductResponse(ProductBase):
    id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
