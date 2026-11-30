"""Business logic for Delivery Partner App (shift, immutable POD, failed delivery, reconciliation)."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from db.models import BatchLot, Order, ProofOfDelivery, Route, RouteStop, User
from delivery_partner.schemas import DeliverStopRequest, FailStopRequest, ShiftCloseRequest
from shared.config import settings
from shared.security import record_audit
from shared.services import append_order_status


def complete_stop_delivery(
    db: Session, rider: User, stop_id: int, payload: DeliverStopRequest
) -> ProofOfDelivery:
    stop = db.query(RouteStop).filter(RouteStop.id == stop_id).first()
    if not stop:
        raise HTTPException(status_code=404, detail="Route stop not found")
    route = db.query(Route).filter(Route.id == stop.route_id, Route.rider_user_id == rider.id).first()
    if not route:
        raise HTTPException(status_code=403, detail="Stop does not belong to your assigned route")

    order = db.query(Order).filter(Order.id == stop.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    existing_pod = db.query(ProofOfDelivery).filter(ProofOfDelivery.order_id == order.id).first()
    if existing_pod:
        raise HTTPException(status_code=400, detail="Immutable POD already recorded for this order")

    if payload.otp != order.delivery_otp:
        raise HTTPException(status_code=400, detail="Invalid delivery OTP")

    pod = ProofOfDelivery(
        order_id=order.id,
        rider_user_id=rider.id,
        otp_verified=True,
        signature_name=payload.signature_name,
        photo_url=payload.photo_url,
        delivered_temp_c=payload.delivered_temp_c,
    )
    db.add(pod)
    stop.status = "delivered"

    for line in order.lines:
        if line.allocated_batch_id:
            batch = db.query(BatchLot).filter(BatchLot.id == line.allocated_batch_id).first()
            if batch and batch.reserved_qty >= line.quantity:
                batch.reserved_qty -= line.quantity

    if order.payment_method == "cod" and payload.cash_collected >= order.total_amount:
        order.payment_status = "paid"
        route.cash_collected = round(route.cash_collected + payload.cash_collected, 2)

    append_order_status(db, order, "delivered", f"Delivered with OTP POD by {rider.full_name}", rider.id)
    record_audit(db, rider.id, "ORDER_DELIVERED_POD", "Order", order.id)
    db.commit()
    db.refresh(pod)
    return pod


def mark_stop_failed(db: Session, rider: User, stop_id: int, payload: FailStopRequest) -> RouteStop:
    stop = db.query(RouteStop).filter(RouteStop.id == stop_id).first()
    if not stop:
        raise HTTPException(status_code=404, detail="Route stop not found")
    route = db.query(Route).filter(Route.id == stop.route_id, Route.rider_user_id == rider.id).first()
    if not route:
        raise HTTPException(status_code=403, detail="Stop does not belong to your assigned route")

    order = db.query(Order).filter(Order.id == stop.order_id).first()
    stop.status = "failed"
    stop.failure_reason = payload.reason_code

    if payload.reason_code == "leakage_damage" and order:
        for line in order.lines:
            if line.allocated_batch_id:
                batch = db.query(BatchLot).filter(BatchLot.id == line.allocated_batch_id).first()
                if batch:
                    batch.qc_status = "quarantine"

    if order:
        append_order_status(
            db, order, "failed", f"Delivery failed: {payload.reason_code} ({payload.notes or ''})", rider.id
        )
    record_audit(db, rider.id, "DELIVERY_FAILED", "RouteStop", stop.id, payload.reason_code)
    db.commit()
    db.refresh(stop)
    return stop


def close_rider_shift(db: Session, rider: User, route_id: int, payload: ShiftCloseRequest) -> Route:
    route = db.query(Route).filter(Route.id == route_id, Route.rider_user_id == rider.id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    if route.dispatch_temp_c and route.dispatch_temp_c > settings.COLD_CHAIN_MAX_TEMP_C:
        record_audit(
            db, rider.id, "COLD_CHAIN_ALERT", "Route", route.id, f"Dispatch temp={route.dispatch_temp_c}C"
        )
    route.crates_returned = payload.crates_returned
    route.shift_status = "closed"
    record_audit(
        db,
        rider.id,
        "SHIFT_CLOSED",
        "Route",
        route.id,
        f"Crates={payload.crates_returned}/{route.crates_issued}, Cash={payload.cash_handed_over}",
    )
    db.commit()
    db.refresh(route)
    return route
