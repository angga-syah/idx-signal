"""Track buy signal performance at D+1, D+3, D+5, D+10, D+30."""
import logging
from datetime import date

from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.models.signal import BuySignal, SignalTracking
from app.models.price import DailyPrice

logger = logging.getLogger(__name__)


def update_tracking(db: Session, as_of_date: date | None = None):
    """Update signal tracking for all unfilled entries up to as_of_date."""
    if as_of_date is None:
        as_of_date = date.today()

    pending = (
        db.query(SignalTracking)
        .filter(
            SignalTracking.is_filled == False,
            SignalTracking.target_date <= as_of_date,
        )
        .all()
    )

    if not pending:
        logger.info("No pending tracking entries to update")
        return 0

    updated = 0
    for tracking in pending:
        signal = db.get(BuySignal, tracking.signal_id)
        if not signal:
            continue

        # Find the closest trading day price
        price = (
            db.query(DailyPrice)
            .filter(
                DailyPrice.stock_id == signal.stock_id,
                DailyPrice.date >= tracking.target_date,
            )
            .order_by(DailyPrice.date.asc())
            .first()
        )

        if not price:
            # Try looking backwards for the nearest trading day
            price = (
                db.query(DailyPrice)
                .filter(
                    DailyPrice.stock_id == signal.stock_id,
                    DailyPrice.date <= tracking.target_date,
                    DailyPrice.date > signal.signal_date,
                )
                .order_by(DailyPrice.date.desc())
                .first()
            )

        if not price:
            continue

        # Get high and low since signal
        high_low = (
            db.query(
                DailyPrice.high,
                DailyPrice.low,
            )
            .filter(
                DailyPrice.stock_id == signal.stock_id,
                DailyPrice.date > signal.signal_date,
                DailyPrice.date <= price.date,
            )
            .all()
        )

        high_since = max((r[0] for r in high_low), default=price.high)
        low_since = min((r[1] for r in high_low), default=price.low)

        entry = signal.entry_price
        change_pct = ((price.close - entry) / entry * 100) if entry > 0 else 0

        tracking.actual_date = price.date
        tracking.close_price = price.close
        tracking.high_since_signal = high_since
        tracking.low_since_signal = low_since
        tracking.price_change_pct = round(change_pct, 2)
        tracking.hit_target = high_since >= signal.target_1
        tracking.hit_stop_loss = low_since <= signal.stop_loss
        tracking.is_filled = True
        updated += 1

    # Mark signals as completed where D+30 is filled
    # Use direct query (not cached relationship) to avoid stale ORM cache
    d30_signal_ids = [
        row[0] for row in
        db.query(SignalTracking.signal_id)
        .filter(SignalTracking.tracking_day == 30, SignalTracking.is_filled == True)
        .all()
    ]

    if d30_signal_ids:
        active_signals = (
            db.query(BuySignal)
            .filter(
                BuySignal.id.in_(d30_signal_ids),
                BuySignal.tracking_status == "active",
            )
            .all()
        )

        for signal in active_signals:
            # Direct query instead of cached relationship
            d30 = (
                db.query(SignalTracking)
                .filter(
                    SignalTracking.signal_id == signal.id,
                    SignalTracking.tracking_day == 30,
                    SignalTracking.is_filled == True,
                )
                .first()
            )
            if d30:
                signal.tracking_status = "completed"
                if d30.price_change_pct is not None:
                    if d30.price_change_pct > 0:
                        signal.final_result = "win"
                    elif d30.price_change_pct < -5:
                        signal.final_result = "loss"
                    else:
                        signal.final_result = "neutral"

    db.commit()
    logger.info(f"Updated {updated} tracking entries")
    return updated
