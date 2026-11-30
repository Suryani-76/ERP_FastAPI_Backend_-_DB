"""Pydantic schemas for Delivery Partner App."""

from typing import Optional
from pydantic import BaseModel, Field


class RiderLoginRequest(BaseModel):
    mobile: str
    otp: str


class ShiftStartRequest(BaseModel):
    dispatch_temp_c: float = Field(..., le=10.0)


class DeliverStopRequest(BaseModel):
    otp: str
    signature_name: Optional[str] = None
    photo_url: Optional[str] = None
    delivered_temp_c: Optional[float] = 3.8
    cash_collected: float = 0.0


class FailStopRequest(BaseModel):
    reason_code: str = Field(
        ...,
        pattern="^(customer_absent|address_issue|vehicle_issue|leakage_damage|route_delay)$",
    )
    notes: Optional[str] = None


class ShiftCloseRequest(BaseModel):
    crates_returned: int = Field(..., ge=0)
    cash_handed_over: float = Field(..., ge=0.0)
