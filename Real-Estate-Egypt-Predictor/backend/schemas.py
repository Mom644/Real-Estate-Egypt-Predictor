from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

Sector = Literal["buy", "rent"]


class PredictRequest(BaseModel):
    """Exactly the 12 model features, plus the sector that selects the BUY or RENT model."""
    sector: Sector
    city: str = Field(min_length=1, max_length=80)
    town: str = Field(min_length=1, max_length=80)
    district: str = Field(min_length=1, max_length=120)
    subdistrict: str = Field(min_length=1, max_length=160)
    completion_status: str = Field(min_length=1, max_length=40)
    furnished: str = Field(min_length=1, max_length=20)
    listing_level: str = Field(min_length=1, max_length=20)
    lat: float = Field(ge=29.0, le=31.0)
    lon: float = Field(ge=30.0, le=32.5)
    bedrooms: int = Field(ge=0, le=10)
    bathrooms: int = Field(ge=0, le=10)
    area_value: float = Field(gt=0, le=2000)

    @field_validator("city", "town", "district", "subdistrict", "completion_status",
                     "furnished", "listing_level", mode="before")
    @classmethod
    def _strip(cls, v):
        if isinstance(v, str):
            v = v.strip()
        return v


class PredictResponse(BaseModel):
    status: Literal["success"] = "success"
    sector: Sector
    predicted_price: int
    currency: Literal["EGP"] = "EGP"
    price_per_sqm: int
    interval_low: Optional[int] = None
    interval_high: Optional[int] = None
    interval_note: Optional[str] = None
    warnings: list[str] = []
