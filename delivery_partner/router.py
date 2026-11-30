"""FastAPI Router for Delivery Partner App Persona (/api/delivery)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import Order, Route, User
from delivery_partner.schemas import (
    DeliverStopRequest,
    FailStopRequest,
    RiderLoginRequest,
    ShiftCloseRequest,
    ShiftStartRequest,
)
from delivery_partner.service import close_rider_shift, complete_stop_delivery, mark_stop_failed
from shared.config import settings
from shared.security import create_access_token, record_audit, require_role
from shared.services import append_order_status

router = APIRouter(prefix="/api/delivery", tags=["Delivery Partner App"])


@router.post("/auth/login")
def rider_login(payload: RiderLoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.mobile == payload.mobile, User.role == "delivery").first()
    if not user or payload.otp != "1234":
        raise HTTPException(status_code=401, detail="Invalid rider credentials (demo OTP: 1234)")
    token = create_access_token(user.id, user.role)
    record_audit(db, user.id, "RIDER_LOGIN", "User", user.id)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "full_name": user.full_name, "role": user.role},
    }


@router.get("/routes")
def get_my_routes(rider: User = Depends(require_role("delivery")), db: Session = Depends(get_db)):
    routes = db.query(Route).filter(Route.rider_user_id == rider.id).order_by(Route.id.desc()).all()
    result = []
    for r in routes:
        stops_data = []
        for s in sorted(r.stops, key=lambda x: x.stop_sequence):
            order = db.query(Order).filter(Order.id == s.order_id).first()
            stops_data.append(
                {
                    "stop_id": s.id,
                    "stop_sequence": s.stop_sequence,
                    "status": s.status,
                    "failure_reason": s.failure_reason,
                    "order_id": order.id if order else None,
                    "order_number": order.order_number if order else None,
                    "channel": order.channel if order else None,
                    "address": order.address_snapshot if order else None,
                    "delivery_slot": order.delivery_slot if order else None,
                    "total_amount": order.total_amount if order else 0.0,
                    "payment_method": order.payment_method if order else None,
                }
            )
        result.append(
            {
                "route_id": r.id,
                "route_code": r.route_code,
                "hub_name": r.hub_name,
                "vehicle_number": r.vehicle_number,
                "shift_status": r.shift_status,
                "dispatch_temp_c": r.dispatch_temp_c,
                "crates_issued": r.crates_issued,
                "cash_collected": r.cash_collected,
                "stops": stops_data,
            }
        )
    return result


@router.post("/routes/{route_id}/start-shift")
def start_shift(
    route_id: int,
    payload: ShiftStartRequest,
    rider: User = Depends(require_role("delivery")),
    db: Session = Depends(get_db),
):
    route = db.query(Route).filter(Route.id == route_id, Route.rider_user_id == rider.id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    if payload.dispatch_temp_c > settings.COLD_CHAIN_MAX_TEMP_C:
        raise HTTPException(
            status_code=400,
            detail=f"Cold-chain check failed: {payload.dispatch_temp_c}°C exceeds max {settings.COLD_CHAIN_MAX_TEMP_C}°C",
        )
    route.dispatch_temp_c = payload.dispatch_temp_c
    route.shift_status = "in_progress"
    for s in route.stops:
        order = db.query(Order).filter(Order.id == s.order_id).first()
        if order and order.status != "delivered":
            append_order_status(db, order, "out_for_delivery", f"Rider {rider.full_name} started route", rider.id)
    db.commit()
    return {"route_id": route.id, "shift_status": route.shift_status, "dispatch_temp_c": route.dispatch_temp_c}


@router.post("/stops/{stop_id}/deliver")
def deliver_stop(
    stop_id: int,
    payload: DeliverStopRequest,
    rider: User = Depends(require_role("delivery")),
    db: Session = Depends(get_db),
):
    pod = complete_stop_delivery(db, rider, stop_id, payload)
    return {
        "pod_id": pod.id,
        "order_id": pod.order_id,
        "otp_verified": pod.otp_verified,
        "delivered_at": pod.delivered_at.isoformat(),
    }


@router.post("/stops/{stop_id}/fail")
def fail_stop(
    stop_id: int,
    payload: FailStopRequest,
    rider: User = Depends(require_role("delivery")),
    db: Session = Depends(get_db),
):
    stop = mark_stop_failed(db, rider, stop_id, payload)
    return {"stop_id": stop.id, "status": stop.status, "failure_reason": stop.failure_reason}


@router.post("/routes/{route_id}/close-shift")
def close_shift(
    route_id: int,
    payload: ShiftCloseRequest,
    rider: User = Depends(require_role("delivery")),
    db: Session = Depends(get_db),
):
    route = close_rider_shift(db, rider, route_id, payload)
    return {
        "route_id": route.id,
        "shift_status": route.shift_status,
        "crates_issued": route.crates_issued,
        "crates_returned": route.crates_returned,
        "cash_collected": route.cash_collected,
    }
