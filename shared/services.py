"""Shared domain control services: serviceability, FEFO batch allocation, pricing & order lifecycle."""

import json
import secrets
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from db.models import (
    BatchLot,
    CustomerProfile,
    DeliveryZone,
    IdempotencyRecord,
    Order,
    OrderStatusHistory,
    OutboxEvent,
    PriceList,
    PriceRule,
    Product,
    ProductVariant,
    WalletTransaction,
)


def validate_serviceability(db: Session, pin_code: str, delivery_slot: Optional[str] = None) -> DeliveryZone:
    """Enforce control principle: no order may bypass serviceability and slot validation."""
    zone = db.query(DeliveryZone).filter(DeliveryZone.pin_code == pin_code).first()
    if not zone or not zone.is_serviceable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"PIN code '{pin_code}' is currently not serviceable for cold-chain delivery.",
        )
    if delivery_slot:
        slots = [s.strip() for s in zone.available_slots.split(",") if s.strip()]
        if delivery_slot not in slots:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Slot '{delivery_slot}' unavailable for PIN '{pin_code}'. Available: {slots}",
            )
    return zone


def resolve_variant_price(
    db: Session,
    variant: ProductVariant,
    channel: str,
    quantity: int,
    business_id: Optional[int] = None,
) -> float:
    """Resolve B2C price or B2B contract/tier price."""
    if channel == "b2c":
        return variant.b2c_price

    if business_id:
        today = date.today()
        rule = (
            db.query(PriceRule)
            .join(PriceList, PriceRule.price_list_id == PriceList.id)
            .filter(
                PriceList.business_id == business_id,
                PriceList.is_active.is_(True),
                PriceList.effective_from <= today,
                (PriceList.effective_to.is_(None)) | (PriceList.effective_to >= today),
                PriceRule.variant_id == variant.id,
                PriceRule.min_qty <= quantity,
            )
            .order_by(PriceRule.min_qty.desc())
            .first()
        )
        if rule:
            return rule.contract_price

    return variant.b2b_base_price


def allocate_fefo_batch(db: Session, variant_id: int, quantity: int) -> BatchLot:
    """Allocate stock using FEFO (First-Expired, First-Out). Never allocates expired/quarantined batches."""
    today = date.today()
    batches = (
        db.query(BatchLot)
        .filter(
            BatchLot.variant_id == variant_id,
            BatchLot.qc_status == "passed",
            BatchLot.expiry_date >= today,
            BatchLot.available_qty >= quantity,
        )
        .order_by(BatchLot.expiry_date.asc())
        .all()
    )
    if not batches:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient non-expired QC-passed stock for variant_id={variant_id} (requested {quantity}).",
        )
    batch = batches[0]
    batch.available_qty -= quantity
    batch.reserved_qty += quantity
    return batch


def release_batch_reservation(db: Session, batch_id: Optional[int], quantity: int) -> None:
    """Release reserved stock back to available if an order is cancelled before dispatch."""
    if not batch_id:
        return
    batch = db.query(BatchLot).filter(BatchLot.id == batch_id).first()
    if batch and batch.reserved_qty >= quantity:
        batch.reserved_qty -= quantity
        batch.available_qty += quantity


def generate_order_number(channel: str) -> str:
    """Generate unique readable order number."""
    ts = datetime.now(timezone.utc).strftime("%y%m%d%H%M")
    rand = secrets.token_hex(2).upper()
    return f"{channel.upper()}-{ts}-{rand}"


def generate_delivery_otp() -> str:
    """Generate 4-digit delivery OTP for POD verification."""
    return f"{secrets.randbelow(9000) + 1000}"


def append_order_status(
    db: Session,
    order: Order,
    new_status: str,
    notes: str,
    actor_user_id: Optional[int] = None,
) -> None:
    """Update order status and append an immutable status history record."""
    order.status = new_status
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            status=new_status,
            notes=notes,
            actor_user_id=actor_user_id,
        )
    )


def get_variant_or_404(db: Session, variant_id: int) -> tuple[ProductVariant, Product]:
    """Fetch active ProductVariant and its parent Product."""
    variant = db.query(ProductVariant).filter(ProductVariant.id == variant_id).first()
    if not variant or variant.status != "active":
        raise HTTPException(status_code=404, detail=f"Product variant {variant_id} not found or inactive")
    product = db.query(Product).filter(Product.id == variant.product_id).first()
    if not product or product.status != "active":
        raise HTTPException(status_code=404, detail=f"Product for variant {variant_id} is not active")
    return variant, product


def record_outbox_event(
    db: Session,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str | int,
    payload: dict,
) -> OutboxEvent:
    """Persist an outbox event inside the active DB transaction."""
    ev = OutboxEvent(
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=str(aggregate_id),
        payload_json=json.dumps(payload, default=str),
        status="pending",
    )
    db.add(ev)
    return ev


def get_idempotent_response(db: Session, idempotency_key: Optional[str], scope: str) -> Optional[dict]:
    """Return cached JSON response if this Idempotency-Key was already processed."""
    if not idempotency_key:
        return None
    rec = (
        db.query(IdempotencyRecord)
        .filter(IdempotencyRecord.idempotency_key == f"{scope}:{idempotency_key}")
        .first()
    )
    if rec:
        return json.loads(rec.response_json)
    return None


def save_idempotent_response(db: Session, idempotency_key: Optional[str], scope: str, response_data: dict) -> None:
    """Save response for an Idempotency-Key inside the active transaction."""
    if not idempotency_key:
        return
    db.add(
        IdempotencyRecord(
            idempotency_key=f"{scope}:{idempotency_key}",
            scope=scope,
            response_json=json.dumps(response_data, default=str),
        )
    )


def apply_wallet_transaction(
    db: Session,
    *,
    user_id: int,
    tx_type: str,
    amount: float,
    reference: str,
    idempotency_key: str,
) -> WalletTransaction:
    """Append-only wallet ledger mutation with idempotency protection."""
    existing = (
        db.query(WalletTransaction)
        .filter(WalletTransaction.idempotency_key == idempotency_key)
        .first()
    )
    if existing:
        return existing

    profile = db.query(CustomerProfile).filter(CustomerProfile.user_id == user_id).first()
    if not profile:
        profile = CustomerProfile(user_id=user_id, wallet_balance=0.0)
        db.add(profile)
        db.flush()

    signed_amount = round(amount, 2)
    if tx_type == "debit":
        if profile.wallet_balance < signed_amount:
            raise HTTPException(status_code=400, detail="Insufficient wallet balance")
        new_balance = round(profile.wallet_balance - signed_amount, 2)
    else:
        new_balance = round(profile.wallet_balance + signed_amount, 2)

    profile.wallet_balance = new_balance
    tx = WalletTransaction(
        user_id=user_id,
        tx_type=tx_type,
        amount=signed_amount,
        balance_after=new_balance,
        reference=reference,
        idempotency_key=idempotency_key,
    )
    db.add(tx)
    db.flush()
    return tx
