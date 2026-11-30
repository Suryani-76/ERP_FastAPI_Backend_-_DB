"""Pydantic schemas for Admin Console."""

from datetime import date
from typing import Optional
from pydantic import BaseModel, Field


class AdminLoginRequest(BaseModel):
    mobile: str
    otp: str


class ProductCreate(BaseModel):
    name: str
    category: str
    fat_percent: Optional[float] = None
    temp_requirement: str = "2°C - 4°C"
    shelf_life_days: int = 3
    tax_rate: float = 0.0
    sku: str
    pack_size: str
    pack_type: str = "bottle"
    case_multiple: int = 1
    mrp: float
    b2c_price: float
    b2b_base_price: float
    is_subscribable: bool = True


class BatchReceiveRequest(BaseModel):
    location_id: int = 1
    variant_id: int
    batch_number: str
    manufacture_date: date
    expiry_date: date
    received_qty: int = Field(..., ge=1)
    storage_temp_c: float = 3.5
    qc_status: str = "passed"


class BatchQCUpdate(BaseModel):
    qc_status: str = Field(..., pattern="^(passed|quarantine|blocked|expired)$")
    reason: str


class KYCReviewRequest(BaseModel):
    kyc_status: str = Field(..., pattern="^(verified|rejected|pending)$")
    notes: Optional[str] = None
    credit_limit: Optional[float] = None
    credit_days: Optional[int] = None
    is_blocked: Optional[bool] = None
    block_reason: Optional[str] = None


class RouteAssignRequest(BaseModel):
    route_code: str
    hub_name: str = "Central Cold Hub"
    rider_user_id: int
    vehicle_number: str
    order_ids: list[int]
