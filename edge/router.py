"""FastAPI Edge API Router (/edge) following v2.0 Architecture Section 4 & 7.

Responsibilities:
- /edge/public/*        : High-throughput serviceability, slots, and searchable catalog reads
- /edge/checkout/validate: Hot-path validation pipeline (serviceability -> price -> stock -> tax -> payment/credit)
- /edge/orders/{id}/stream: Live order status stream via Server-Sent Events (SSE)
- /edge/webhooks/razorpay: Signature-verified, idempotent webhook intake inbox
"""

import hashlib
import hmac
import json
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import (
    BatchLot,
    Business,
    CreditProfile,
    CustomerProfile,
    Order,
    PaymentEvent,
    Product,
    User,
)
from domain.rules import calculate_checkout_totals, calculate_line_totals, compute_earliest_delivery_date
from shared.config import settings
from shared.security import get_current_user
from shared.services import (
    apply_wallet_transaction,
    get_variant_or_404,
    record_outbox_event,
    resolve_variant_price,
    validate_serviceability,
)

router = APIRouter(prefix="/edge", tags=["Edge API (Reads, Validation, SSE, Webhooks)"])


class CheckoutValidateItem(BaseModel):
    variant_id: int
    quantity: int = Field(..., ge=1)


class CheckoutValidateRequest(BaseModel):
    channel: str = Field(..., pattern="^(b2c|b2b)$")
    pin_code: str
    delivery_slot: str
    payment_method: str = "online"
    coupon_code: Optional[str] = None
    items: list[CheckoutValidateItem]


@router.get("/public/serviceability/{pin_code}")
def edge_serviceability(pin_code: str, db: Session = Depends(get_db)):
    """High-throughput PIN serviceability, hub, slots, and IST cut-off check."""
    zone = validate_serviceability(db, pin_code)
    earliest_date, before_cutoff = compute_earliest_delivery_date(
        cutoff_hour_ist=settings.SUBSCRIPTION_CUTOFF_HOUR
    )
    return {
        "pin_code": zone.pin_code,
        "zone_name": zone.zone_name,
        "city": zone.city,
        "hub_name": zone.hub_name,
        "delivery_fee": zone.delivery_fee,
        "free_delivery_threshold": zone.free_delivery_threshold,
        "available_slots": [s.strip() for s in zone.available_slots.split(",") if s.strip()],
        "earliest_delivery_date": earliest_date.isoformat(),
        "before_cutoff_ist": before_cutoff,
        "cutoff_hour_ist": settings.SUBSCRIPTION_CUTOFF_HOUR,
    }


@router.get("/public/catalog")
def edge_public_catalog(
    q: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """High-throughput searchable/filterable catalog read with FEFO stock availability."""
    query = db.query(Product).filter(Product.status == "active")
    if category:
        query = query.filter(Product.category.ilike(f"%{category}%"))
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%") | Product.category.ilike(f"%{q}%"))

    today = date.today()
    products = query.all()
    results = []
    for p in products:
        variants_out = []
        for v in p.variants:
            if v.status != "active":
                continue
            avail = (
                db.query(BatchLot)
                .filter(
                    BatchLot.variant_id == v.id,
                    BatchLot.qc_status == "passed",
                    BatchLot.expiry_date >= today,
                )
                .all()
            )
            stock_qty = sum(b.available_qty for b in avail)
            variants_out.append(
                {
                    "id": v.id,
                    "sku": v.sku,
                    "pack_size": v.pack_size,
                    "pack_type": v.pack_type,
                    "case_multiple": v.case_multiple,
                    "mrp": v.mrp,
                    "b2c_price": v.b2c_price,
                    "b2b_base_price": v.b2b_base_price,
                    "is_subscribable": v.is_subscribable,
                    "available_stock": stock_qty,
                }
            )
        results.append(
            {
                "id": p.id,
                "name": p.name,
                "brand": p.brand,
                "category": p.category,
                "fat_percent": p.fat_percent,
                "temp_requirement": p.temp_requirement,
                "shelf_life_days": p.shelf_life_days,
                "tax_rate": p.tax_rate,
                "variants": variants_out,
            }
        )
    return results


@router.post("/checkout/validate")
def edge_validate_checkout(
    payload: CheckoutValidateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Hot-path checkout validation in fixed order: serviceability -> price -> stock -> tax -> payment/credit."""
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    # 1. Serviceability & slot
    zone = validate_serviceability(db, payload.pin_code, payload.delivery_slot)

    biz: Optional[Business] = None
    if payload.channel == "b2b":
        biz = db.query(Business).filter(Business.owner_user_id == user.id).first()
        if not biz or biz.kyc_status != "verified":
            raise HTTPException(status_code=403, detail="B2B KYC must be verified before checkout")

    today = date.today()
    subtotal = 0.0
    tax_total = 0.0
    lines_preview = []

    # 2. Price, 3. Stock (FEFO availability check without reserving), 4. Tax
    for item in payload.items:
        variant, product = get_variant_or_404(db, item.variant_id)
        if payload.channel == "b2b" and item.quantity % variant.case_multiple != 0:
            raise HTTPException(
                status_code=400,
                detail=f"SKU {variant.sku} must be ordered in case multiples of {variant.case_multiple}",
            )
        batch = (
            db.query(BatchLot)
            .filter(
                BatchLot.variant_id == variant.id,
                BatchLot.qc_status == "passed",
                BatchLot.expiry_date >= today,
                BatchLot.available_qty >= item.quantity,
            )
            .order_by(BatchLot.expiry_date.asc())
            .first()
        )
        if not batch:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient non-expired QC-passed stock for {variant.sku} (requested {item.quantity})",
            )

        unit_price = resolve_variant_price(
            db, variant, payload.channel, item.quantity, business_id=biz.id if biz else None
        )
        calc = calculate_line_totals(unit_price, item.quantity, product.tax_rate)
        subtotal += calc.subtotal
        tax_total += calc.tax_amount
        lines_preview.append(
            {
                "variant_id": variant.id,
                "sku": variant.sku,
                "product_name": f"{product.name} ({variant.pack_size})",
                "quantity": item.quantity,
                "unit_price": unit_price,
                "tax_amount": calc.tax_amount,
                "line_total": calc.line_total,
                "fefo_batch": batch.batch_number,
                "fefo_expiry": batch.expiry_date.isoformat(),
            }
        )

    if payload.channel == "b2c" and subtotal < settings.MIN_B2C_ORDER_AMOUNT:
        raise HTTPException(
            status_code=400,
            detail=f"Minimum B2C order amount is {settings.MIN_B2C_ORDER_AMOUNT}",
        )

    summary = calculate_checkout_totals(
        subtotal=subtotal,
        tax_total=tax_total,
        delivery_fee=zone.delivery_fee,
        free_delivery_threshold=zone.free_delivery_threshold,
        coupon_code=payload.coupon_code,
        channel=payload.channel,
    )

    # 5. Payment / Credit check
    payment_note = "ok"
    requires_approval = False
    if payload.channel == "b2c" and payload.payment_method == "wallet":
        prof = db.query(CustomerProfile).filter(CustomerProfile.user_id == user.id).first()
        bal = prof.wallet_balance if prof else 0.0
        if bal < summary.total_amount:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient wallet balance (available ₹{bal}, required ₹{summary.total_amount})",
            )
        payment_note = f"wallet_ok (remaining ₹{round(bal - summary.total_amount, 2)})"
    elif payload.channel == "b2b" and payload.payment_method == "credit":
        cp = db.query(CreditProfile).filter(CreditProfile.business_id == biz.id).first()
        if not cp or cp.is_blocked or cp.overdue_amount > 0:
            raise HTTPException(status_code=403, detail="B2B credit profile is blocked or has overdue balance")
        avail_credit = round(cp.credit_limit - cp.used_credit, 2)
        if summary.total_amount > avail_credit:
            raise HTTPException(
                status_code=403,
                detail=f"Order total ₹{summary.total_amount} exceeds available credit ₹{avail_credit}",
            )
        requires_approval = summary.total_amount >= settings.B2B_APPROVAL_THRESHOLD
        payment_note = (
            f"credit_ok (approval required >= ₹{settings.B2B_APPROVAL_THRESHOLD})"
            if requires_approval
            else f"credit_ok (available ₹{avail_credit})"
        )

    earliest_date, before_cutoff = compute_earliest_delivery_date(
        cutoff_hour_ist=settings.SUBSCRIPTION_CUTOFF_HOUR
    )

    return {
        "valid": True,
        "channel": payload.channel,
        "hub_name": zone.hub_name,
        "earliest_delivery_date": earliest_date.isoformat(),
        "before_cutoff_ist": before_cutoff,
        "requires_b2b_approval": requires_approval,
        "payment_check": payment_note,
        "subtotal": summary.subtotal,
        "discount_amount": summary.discount_amount,
        "delivery_fee": summary.delivery_fee,
        "tax_amount": summary.tax_amount,
        "total_amount": summary.total_amount,
        "lines": lines_preview,
    }


@router.get("/orders/{order_id}/stream")
def edge_order_status_stream(
    order_id: int,
    token: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Server-Sent Events (SSE) endpoint streaming live order status and append-only timeline."""
    from shared.security import decode_access_token

    raw_token = token
    if not raw_token and authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing access token")

    claims = decode_access_token(raw_token)
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if claims.get("role") != "admin" and order.user_id != claims.get("sub"):
        raise HTTPException(status_code=403, detail="Not authorized to track this order")

    snapshot = {
        "order_id": order.id,
        "order_number": order.order_number,
        "status": order.status,
        "approval_status": order.approval_status,
        "payment_status": order.payment_status,
        "delivery_slot": order.delivery_slot,
        "delivery_otp": order.delivery_otp,
        "timeline": [
            {
                "status": h.status,
                "notes": h.notes,
                "created_at": h.created_at.isoformat(),
            }
            for h in order.status_history
        ],
    }

    def event_generator():
        yield f"event: order_status\ndata: {json.dumps(snapshot)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/webhooks/razorpay")
async def edge_razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Verify Razorpay HMAC-SHA256 signature, store once in payment_events inbox, and apply wallet top-up."""
    raw_body = await request.body()
    expected_sig = hmac.new(
        settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()

    if not x_razorpay_signature or not hmac.compare_digest(x_razorpay_signature, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid Razorpay webhook signature")

    data = json.loads(raw_body.decode("utf-8"))
    event_id = data.get("event_id") or data.get("id")
    event_type = data.get("event", "payment.captured")
    if not event_id:
        raise HTTPException(status_code=400, detail="Missing event_id in webhook payload")

    existing = db.query(PaymentEvent).filter(PaymentEvent.provider_event_id == event_id).first()
    if existing:
        return {"status": "duplicate_ignored", "event_id": event_id}

    pe = PaymentEvent(
        provider="razorpay",
        provider_event_id=event_id,
        event_type=event_type,
        payload_json=raw_body.decode("utf-8"),
        signature_verified=True,
        processed=False,
    )
    db.add(pe)
    db.flush()

    # Process wallet top-up if payment.captured with user_id & amount
    wallet_credited = False
    if event_type == "payment.captured" and data.get("user_id") and data.get("amount"):
        tx = apply_wallet_transaction(
            db,
            user_id=int(data["user_id"]),
            tx_type="topup",
            amount=float(data["amount"]),
            reference=f"Razorpay {event_id}",
            idempotency_key=f"rzp:{event_id}",
        )
        pe.processed = True
        wallet_credited = True
        record_outbox_event(
            db,
            "wallet.credited",
            "WalletTransaction",
            tx.id,
            {"user_id": tx.user_id, "amount": tx.amount, "balance_after": tx.balance_after},
        )

    db.commit()
    return {"status": "accepted", "event_id": event_id, "wallet_credited": wallet_credited}
