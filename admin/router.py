"""FastAPI Router for Admin Console Persona (/api/admin)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from admin.schemas import (
    AdminLoginRequest,
    BatchQCUpdate,
    BatchReceiveRequest,
    KYCReviewRequest,
    ProductCreate,
    RouteAssignRequest,
)
from admin.service import assign_orders_to_route, compute_dashboard_kpis
from db.database import get_db
from db.models import (
    AuditLog,
    BatchLot,
    Business,
    CreditProfile,
    Order,
    Product,
    ProductVariant,
    Route,
    User,
)
from shared.security import create_access_token, record_audit, require_role
from shared.services import append_order_status

router = APIRouter(prefix="/api/admin", tags=["Admin Console"])


@router.post("/auth/login")
def admin_login(payload: AdminLoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.mobile == payload.mobile, User.role == "admin").first()
    if not user or payload.otp != "1234":
        raise HTTPException(status_code=401, detail="Invalid admin credentials (demo OTP: 1234)")
    token = create_access_token(user.id, user.role)
    record_audit(db, user.id, "ADMIN_LOGIN", "User", user.id)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "full_name": user.full_name, "role": user.role},
    }


@router.get("/dashboard")
def admin_dashboard(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    return compute_dashboard_kpis(db)


@router.post("/catalog/products")
def create_product_with_variant(
    payload: ProductCreate, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)
):
    prod = Product(
        name=payload.name,
        category=payload.category,
        fat_percent=payload.fat_percent,
        temp_requirement=payload.temp_requirement,
        shelf_life_days=payload.shelf_life_days,
        tax_rate=payload.tax_rate,
        status="active",
    )
    db.add(prod)
    db.flush()
    variant = ProductVariant(
        product_id=prod.id,
        sku=payload.sku,
        pack_size=payload.pack_size,
        pack_type=payload.pack_type,
        case_multiple=payload.case_multiple,
        mrp=payload.mrp,
        b2c_price=payload.b2c_price,
        b2b_base_price=payload.b2b_base_price,
        is_subscribable=payload.is_subscribable,
        status="active",
    )
    db.add(variant)
    record_audit(db, user.id, "PRODUCT_CREATED", "Product", prod.id, f"SKU={payload.sku}")
    db.commit()
    return {"product_id": prod.id, "variant_id": variant.id, "sku": variant.sku}


@router.get("/inventory/batches")
def list_batches(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    batches = db.query(BatchLot).order_by(BatchLot.expiry_date.asc()).all()
    return [
        {
            "id": b.id,
            "variant_id": b.variant_id,
            "batch_number": b.batch_number,
            "expiry_date": b.expiry_date.isoformat(),
            "available_qty": b.available_qty,
            "reserved_qty": b.reserved_qty,
            "qc_status": b.qc_status,
            "storage_temp_c": b.storage_temp_c,
        }
        for b in batches
    ]


@router.post("/inventory/batches")
def receive_batch(
    payload: BatchReceiveRequest, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)
):
    batch = BatchLot(
        location_id=payload.location_id,
        variant_id=payload.variant_id,
        batch_number=payload.batch_number,
        manufacture_date=payload.manufacture_date,
        expiry_date=payload.expiry_date,
        received_qty=payload.received_qty,
        available_qty=payload.received_qty,
        qc_status=payload.qc_status,
        storage_temp_c=payload.storage_temp_c,
    )
    db.add(batch)
    record_audit(db, user.id, "BATCH_RECEIVED", "BatchLot", payload.batch_number, f"Qty={payload.received_qty}")
    db.commit()
    db.refresh(batch)
    return {"batch_id": batch.id, "batch_number": batch.batch_number}


@router.patch("/inventory/batches/{batch_id}/qc")
def update_batch_qc(
    batch_id: int,
    payload: BatchQCUpdate,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    batch = db.query(BatchLot).filter(BatchLot.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    batch.qc_status = payload.qc_status
    record_audit(db, user.id, "BATCH_QC_UPDATED", "BatchLot", batch.id, f"{payload.qc_status}: {payload.reason}")
    db.commit()
    return {"batch_id": batch.id, "qc_status": batch.qc_status}


@router.get("/b2b/businesses")
def list_businesses(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    businesses = db.query(Business).all()
    return [
        {
            "id": b.id,
            "legal_name": b.legal_name,
            "business_type": b.business_type,
            "tax_id": b.tax_id,
            "kyc_status": b.kyc_status,
            "credit_limit": b.credit_profile.credit_limit if b.credit_profile else 0.0,
            "used_credit": b.credit_profile.used_credit if b.credit_profile else 0.0,
            "is_blocked": b.credit_profile.is_blocked if b.credit_profile else False,
        }
        for b in businesses
    ]


@router.patch("/b2b/businesses/{business_id}/review")
def review_b2b_kyc(
    business_id: int,
    payload: KYCReviewRequest,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    biz.kyc_status = payload.kyc_status
    if payload.notes is not None:
        biz.kyc_notes = payload.notes

    cp = db.query(CreditProfile).filter(CreditProfile.business_id == biz.id).first()
    if cp:
        if payload.credit_limit is not None:
            cp.credit_limit = payload.credit_limit
        if payload.credit_days is not None:
            cp.credit_days = payload.credit_days
        if payload.is_blocked is not None:
            cp.is_blocked = payload.is_blocked
            cp.block_reason = payload.block_reason

    record_audit(db, user.id, "B2B_KYC_REVIEWED", "Business", biz.id, f"Status={payload.kyc_status}")
    db.commit()
    return {"business_id": biz.id, "kyc_status": biz.kyc_status}


@router.get("/orders")
def list_all_orders(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    orders = db.query(Order).order_by(Order.id.desc()).all()
    return [
        {
            "id": o.id,
            "order_number": o.order_number,
            "channel": o.channel,
            "pin_code": o.pin_code,
            "delivery_slot": o.delivery_slot,
            "total_amount": o.total_amount,
            "status": o.status,
            "payment_status": o.payment_status,
        }
        for o in orders
    ]


@router.patch("/orders/{order_id}/pack")
def mark_order_packed(order_id: int, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    append_order_status(db, order, "packed", "Warehouse QC passed & cold-chain packed", user.id)
    record_audit(db, user.id, "ORDER_PACKED", "Order", order.id)
    db.commit()
    return {"order_id": order.id, "status": order.status}


@router.get("/riders")
def list_riders(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    riders = db.query(User).filter(User.role == "delivery").all()
    return [{"id": r.id, "full_name": r.full_name, "mobile": r.mobile} for r in riders]


@router.post("/routes/assign")
def create_or_assign_route(
    payload: RouteAssignRequest, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)
):
    route = assign_orders_to_route(db, user, payload)
    return {"route_id": route.id, "route_code": route.route_code, "shift_status": route.shift_status}


@router.get("/routes")
def list_routes(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    routes = db.query(Route).order_by(Route.id.desc()).all()
    return [
        {
            "id": r.id,
            "route_code": r.route_code,
            "rider_user_id": r.rider_user_id,
            "vehicle_number": r.vehicle_number,
            "shift_status": r.shift_status,
            "stops_count": len(r.stops),
        }
        for r in routes
    ]


@router.get("/audit-logs")
def list_audit_logs(limit: int = 50, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "actor_user_id": l.actor_user_id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
