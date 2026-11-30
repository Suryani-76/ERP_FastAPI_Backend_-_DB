"""Business logic for Admin Console (KPIs, Batch QC, KYC approvals, Route assignment)."""

from datetime import date, timedelta
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from admin.schemas import RouteAssignRequest
from db.models import (
    BatchLot,
    Business,
    Order,
    ReturnClaim,
    Route,
    RouteStop,
    User,
)
from shared.security import record_audit
from shared.services import append_order_status


def compute_dashboard_kpis(db: Session) -> dict:
    total_orders = db.query(func.count(Order.id)).scalar() or 0
    delivered_orders = db.query(func.count(Order.id)).filter(Order.status == "delivered").scalar() or 0
    total_revenue = db.query(func.coalesce(func.sum(Order.total_amount), 0.0)).scalar() or 0.0
    b2c_orders = db.query(func.count(Order.id)).filter(Order.channel == "b2c").scalar() or 0
    b2b_orders = db.query(func.count(Order.id)).filter(Order.channel == "b2b").scalar() or 0

    near_expiry_cutoff = date.today() + timedelta(days=3)
    near_expiry_batches = (
        db.query(func.count(BatchLot.id))
        .filter(BatchLot.expiry_date <= near_expiry_cutoff, BatchLot.available_qty > 0)
        .scalar()
        or 0
    )
    open_claims = db.query(func.count(ReturnClaim.id)).filter(ReturnClaim.status == "open").scalar() or 0
    pending_kyc = db.query(func.count(Business.id)).filter(Business.kyc_status == "pending").scalar() or 0

    fill_rate = round((delivered_orders / total_orders) * 100, 1) if total_orders > 0 else 100.0
    return {
        "total_orders": total_orders,
        "delivered_orders": delivered_orders,
        "fill_rate_pct": fill_rate,
        "total_revenue": round(float(total_revenue), 2),
        "b2c_orders": b2c_orders,
        "b2b_orders": b2b_orders,
        "near_expiry_batches": near_expiry_batches,
        "open_claims": open_claims,
        "pending_kyc": pending_kyc,
    }


def assign_orders_to_route(db: Session, admin_user: User, payload: RouteAssignRequest) -> Route:
    rider = db.query(User).filter(User.id == payload.rider_user_id, User.role == "delivery").first()
    if not rider:
        raise HTTPException(status_code=404, detail="Delivery rider not found")

    route = db.query(Route).filter(Route.route_code == payload.route_code).first()
    if not route:
        route = Route(
            route_code=payload.route_code,
            hub_name=payload.hub_name,
            rider_user_id=rider.id,
            vehicle_number=payload.vehicle_number,
            route_date=date.today(),
            crates_issued=len(payload.order_ids),
        )
        db.add(route)
        db.flush()

    existing_stops = db.query(RouteStop).filter(RouteStop.route_id == route.id).count()
    for idx, oid in enumerate(payload.order_ids, start=existing_stops + 1):
        order = db.query(Order).filter(Order.id == oid).first()
        if not order:
            raise HTTPException(status_code=404, detail=f"Order {oid} not found")
        already = db.query(RouteStop).filter(RouteStop.order_id == oid).first()
        if already:
            raise HTTPException(status_code=400, detail=f"Order {order.order_number} is already assigned to a route")

        db.add(RouteStop(route_id=route.id, order_id=order.id, stop_sequence=idx))
        append_order_status(
            db, order, "dispatched", f"Assigned to route {route.route_code} (Rider: {rider.full_name})", admin_user.id
        )

    record_audit(
        db,
        admin_user.id,
        "ROUTE_ASSIGNED",
        "Route",
        route.id,
        f"Orders={payload.order_ids}, Rider={rider.id}",
    )
    db.commit()
    db.refresh(route)
    return route
