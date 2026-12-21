"""Pure domain rules: IST cut-off calculation, subscription schedule preview, pricing & tax.

Zero framework imports (no FastAPI, Django, or SQLAlchemy) so these functions
can be shared cleanly across Django, FastAPI Edge, and Celery workers.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional

IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class LineCalculation:
    subtotal: float
    tax_amount: float
    line_total: float


@dataclass(frozen=True)
class CheckoutSummary:
    subtotal: float
    discount_amount: float
    delivery_fee: float
    tax_amount: float
    total_amount: float


def compute_earliest_delivery_date(
    now_utc: Optional[datetime] = None,
    cutoff_hour_ist: int = 22,
) -> tuple[date, bool]:
    """Return (earliest_delivery_date, is_before_cutoff) in hub local time (IST).

    Before cut-off (default 22:00 IST): changes/orders apply to tomorrow.
    At or after cut-off: changes/orders apply from the day after tomorrow.
    """
    current_utc = now_utc or datetime.now(timezone.utc)
    now_ist = current_utc.astimezone(IST)
    before_cutoff = now_ist.hour < cutoff_hour_ist
    days_ahead = 1 if before_cutoff else 2
    return (now_ist.date() + timedelta(days=days_ahead)), before_cutoff


def is_schedule_due_on(
    *,
    start_date: date,
    frequency: str,
    target_date: date,
    end_date: Optional[date] = None,
    selected_days: Optional[str] = None,
    paused_from: Optional[date] = None,
    paused_to: Optional[date] = None,
    skipped_dates: Iterable[str] = (),
) -> bool:
    """Pure schedule resolver for B2C subscriptions."""
    if target_date < start_date:
        return False
    if end_date and target_date > end_date:
        return False
    if paused_from and paused_to and paused_from <= target_date <= paused_to:
        return False
    skipped_set = {d.strip() for d in skipped_dates if d and d.strip()}
    if target_date.isoformat() in skipped_set:
        return False

    delta_days = (target_date - start_date).days
    if frequency == "daily":
        return True
    if frequency == "alternate_day":
        return delta_days % 2 == 0
    if frequency == "fortnightly":
        return delta_days % 14 == 0
    if frequency == "selected_days":
        day_abbr = target_date.strftime("%a").lower()
        allowed = {d.strip()[:3].lower() for d in (selected_days or "").split(",") if d.strip()}
        return day_abbr in allowed
    return False


def preview_subscription_calendar(
    *,
    start_date: date,
    frequency: str,
    daily_order_total: float,
    end_date: Optional[date] = None,
    selected_days: Optional[str] = None,
    paused_from: Optional[date] = None,
    paused_to: Optional[date] = None,
    skipped_dates: Iterable[str] = (),
    horizon_days: int = 30,
) -> dict:
    """Generate a calendar preview and estimated cost over the next `horizon_days`."""
    delivery_dates: list[str] = []
    for offset in range(horizon_days):
        d = start_date + timedelta(days=offset)
        if is_schedule_due_on(
            start_date=start_date,
            frequency=frequency,
            target_date=d,
            end_date=end_date,
            selected_days=selected_days,
            paused_from=paused_from,
            paused_to=paused_to,
            skipped_dates=skipped_dates,
        ):
            delivery_dates.append(d.isoformat())

    return {
        "horizon_days": horizon_days,
        "delivery_count": len(delivery_dates),
        "delivery_dates": delivery_dates,
        "per_delivery_total": round(daily_order_total, 2),
        "estimated_period_cost": round(daily_order_total * len(delivery_dates), 2),
    }


def calculate_line_totals(unit_price: float, quantity: int, tax_rate: float) -> LineCalculation:
    """Calculate line subtotal, tax, and total."""
    sub = round(unit_price * quantity, 2)
    tax = round(sub * tax_rate, 2)
    return LineCalculation(subtotal=sub, tax_amount=tax, line_total=round(sub + tax, 2))


def calculate_checkout_totals(
    *,
    subtotal: float,
    tax_total: float,
    delivery_fee: float,
    free_delivery_threshold: float,
    coupon_code: Optional[str] = None,
    channel: str = "b2c",
) -> CheckoutSummary:
    """Compute checkout totals with coupon and free-delivery threshold rules."""
    discount = 0.0
    if channel == "b2c" and coupon_code and coupon_code.strip().upper() == "FRESH10":
        discount = round(subtotal * 0.10, 2)
    fee = 0.0 if (channel == "b2b" or subtotal >= free_delivery_threshold) else delivery_fee
    total = round(subtotal - discount + fee + tax_total, 2)
    return CheckoutSummary(
        subtotal=round(subtotal, 2),
        discount_amount=discount,
        delivery_fee=round(fee, 2),
        tax_amount=round(tax_total, 2),
        total_amount=total,
    )
