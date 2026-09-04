"""Track accumulation signal performance at D+5, D+10, D+20, D+30, D+40...D+90."""
import logging
from datetime import date

from sqlalchemy.orm import Session

from app.models.accumulation import AccumulationSignal, AccumulationTracking
from app.models.price import DailyPrice
from app.services.signal_engine import nth_trading_day

logger = logging.getLogger(__name__)

ACC_TRACKING_DAYS = [5, 10, 20, 30, 40, 50, 60, 70, 80, 90]


def update_accumulation_tracking(db: Session, as_of_date: date | None = None) -> int:
    """Fill unfilled AccumulationTracking rows whose target_date has passed."""
    if as_of_date is None:
        as_of_date = date.today()

    pending = (
        db.query(AccumulationTracking)
        .filter(
            AccumulationTracking.is_filled == False,
            AccumulationTracking.target_date <= as_of_date,
        )
        .all()
    )

    if not pending:
        logger.info("No pending accumulation tracking entries to update")
        return 0

    updated = 0
    for tracking in pending:
        signal = db.get(AccumulationSignal, tracking.signal_id)
        if not signal:
            continue

        # Find price on or after target_date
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
            # Fallback: nearest trading day before target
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

        # High and low since signal
        high_low = (
            db.query(DailyPrice.high, DailyPrice.low)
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
        change_pct = ((price.close - entry) / entry * 100) if entry and entry > 0 else 0

        tracking.actual_date = price.date
        tracking.close_price = price.close
        tracking.high_since_signal = high_since
        tracking.low_since_signal = low_since
        tracking.price_change_pct = round(change_pct, 2)
        tracking.hit_target = high_since >= signal.target_1 if signal.target_1 else False
        tracking.hit_stop_loss = low_since <= signal.stop_loss if signal.stop_loss else False
        tracking.is_filled = True
        updated += 1

    db.commit()
    logger.info(f"Updated {updated} accumulation tracking entries")
    return updated


def backfill_accumulation_tracking(db: Session) -> tuple[int, int]:
    """Create missing AccumulationTracking rows for all existing signals, then fill them.

    Returns (rows_added, rows_filled).
    """
    signals = db.query(AccumulationSignal).all()
    logger.info(f"Backfilling tracking for {len(signals)} accumulation signals, days={ACC_TRACKING_DAYS}")

    existing = set(
        db.query(AccumulationTracking.signal_id, AccumulationTracking.tracking_day).all()
    )

    added = 0
    for sig in signals:
        for day in ACC_TRACKING_DAYS:
            if (sig.id, day) not in existing:
                target = nth_trading_day(sig.signal_date, day)
                db.add(AccumulationTracking(
                    signal_id=sig.id,
                    tracking_day=day,
                    target_date=target,
                ))
                added += 1

    db.commit()
    logger.info(f"Added {added} missing accumulation tracking rows")

    filled = update_accumulation_tracking(db)
    return added, filled
