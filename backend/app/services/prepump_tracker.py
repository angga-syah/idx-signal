"""Track pre-pump signal breakout performance.

Checks if stocks that had pre-pump signals later broke out (price > 5-day high
at time of signal + 5%). Updates has_broken_out, breakout_date, breakout_pct.
"""
import logging
from datetime import date

from sqlalchemy.orm import Session

from app.models.prepump_signal import PrepumpSignal
from app.models.price import DailyPrice

logger = logging.getLogger(__name__)


def update_prepump_tracking(db: Session, as_of_date: date | None = None) -> int:
    """Update breakout tracking for unfilled prepump signals."""
    if as_of_date is None:
        as_of_date = date.today()

    # Only check signals not yet broken out, older than 1 day, within 60 days
    from datetime import timedelta
    cutoff_old = as_of_date - timedelta(days=60)
    cutoff_new = as_of_date - timedelta(days=1)

    pending = (
        db.query(PrepumpSignal)
        .filter(
            PrepumpSignal.has_broken_out == False,
            PrepumpSignal.signal_date >= cutoff_old,
            PrepumpSignal.signal_date <= cutoff_new,
        )
        .all()
    )

    if not pending:
        return 0

    updated = 0
    for signal in pending:
        # Get all prices since signal date
        prices = (
            db.query(DailyPrice)
            .filter(
                DailyPrice.stock_id == signal.stock_id,
                DailyPrice.date > signal.signal_date,
                DailyPrice.date <= as_of_date,
            )
            .order_by(DailyPrice.date.asc())
            .all()
        )

        if not prices:
            continue

        entry = signal.entry_price or 0
        if entry <= 0:
            continue

        # Check if price ever hit +7% from entry (breakout confirmation)
        for price in prices:
            if price.high and price.high >= entry * 1.07:
                pct = (price.high - entry) / entry * 100
                signal.has_broken_out = True
                signal.breakout_date = price.date
                signal.breakout_pct = round(pct, 2)
                updated += 1
                break

    db.commit()
    logger.info("Prepump tracking updated: %d breakouts found", updated)
    return updated
