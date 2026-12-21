"""Pydantic v2 schemas for the complete B2B Buyer Portal FigJam flow APIs."""

from datetime import date
from typing import Optional
from pydantic import BaseModel, Field

from b2b.schemas import BulkOrderItem


class AuthRegisterRequest(BaseModel):
    mobile: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = None
    full_name: str = "Business Buyer"
    role: str = "b2b"
    password: Optional[str] = None


class AuthLoginRequest(BaseModel):
    mobile: Optional[str] = None
    email: Optional[str] = None
    otp: Optional[str] = "1234"
    password: Optional[str] = None


class AuthForgotResetRequest(BaseModel):
    mobile: Optional[str] = None
    email: Optional[str] = None
    otp: Optional[str] = None
    new_password: Optional[str] = None


class KYCSubmitRequest(BaseModel):
    legal_name: str
    business_type: str = "hotel"
    tax_id: str
    country: str = "India"
    contact_name: str = "Procurement Lead"
    contact_phone: str = "9000000002"
    bill_to_address: str = "MG Road, Bengaluru"
    ship_to_address: str = "Kitchen Gate, Bengaluru"
    pin_code: str = "560001"
    requires_po: bool = True


class BusinessProfileUpdateRequest(BaseModel):
    legal_name: Optional[str] = None
    business_type: Optional[str] = None
    sales_owner: Optional[str] = None
    requires_po: Optional[bool] = None


class DocumentUploadRequest(BaseModel):
    doc_type: str  # India: PAN, GSTIN, Business proof, Address proof, Bank proof | Intl: Trade Licence, Registration Docs, Passport/ID, Address proof, Bank Proof
    doc_number: str
    file_url: Optional[str] = None


class AdminKYCActionRequest(BaseModel):
    notes: Optional[str] = None
    credit_limit: Optional[float] = None
    credit_days: Optional[int] = None
    missing_docs: Optional[list[str]] = None


class QuotationCreateRequest(BaseModel):
    title: str
    valid_until: Optional[date] = None
    items: list[BulkOrderItem]


class BulkRequestCreate(BaseModel):
    branch_id: Optional[int] = None
    items: list[BulkOrderItem]


class ManagerDecisionRequest(BaseModel):
    reason: Optional[str] = None
    notes: Optional[str] = None


class B2BCartItemInput(BaseModel):
    variant_id: int
    quantity: int = Field(..., ge=1)


class B2BCartQtyUpdate(BaseModel):
    quantity: int = Field(..., ge=0)


class PurchaseOrderUpdateRequest(BaseModel):
    po_number: Optional[str] = None
    delivery_slot: Optional[str] = None
    requested_delivery_date: Optional[date] = None


class PaymentCreateRequest(BaseModel):
    order_id: Optional[int] = None
    invoice_id: Optional[int] = None
    amount: float = Field(..., gt=0)
    method: str = "UPI"
    country_code: str = "IN"


class OrderStatusUpdateRequest(BaseModel):
    status: str
    notes: Optional[str] = None


class OrderHoldRequest(BaseModel):
    reason: str = "Credit hold / manual review"


class CreditIncreaseRequest(BaseModel):
    requested_limit: float = Field(..., gt=0)
    reason: str = "Higher seasonal volume"


class SupportRequest(BaseModel):
    subject: str
    message: str


class DeliveryProofRequest(BaseModel):
    otp: Optional[str] = None
    signature_name: Optional[str] = None
    photo_url: Optional[str] = None
    delivered_temp_c: Optional[float] = 3.8


class ReturnRequestCreate(BaseModel):
    order_id: int
    claim_type: str = Field(default="damage", pattern="^(leakage|damage|wrong_item|shortage|expiry)$")
    description: str
    evidence_url: Optional[str] = None


class DocumentAttachRequest(BaseModel):
    file_url: str
    notes: Optional[str] = None


class CancelRequestCreate(BaseModel):
    reason: str = "Damaged / expired items"
    document_url: Optional[str] = None


class CreditNoteCreateRequest(BaseModel):
    order_id: Optional[int] = None
    amount: float = Field(..., gt=0)
    reason: str = "Approved cancellation / damaged goods credit note"
