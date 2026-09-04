"""Snapshot IDX TradingSummary to DB (upsert by date+ticker)."""
import logging
import time
from datetime import date, datetime, timezone, timedelta

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def snapshot_idx_to_db(db: Session, target_date: date | None = None) -> tuple[int, list]:
    """Fetch IDX TradingSummary for target_date and upsert to idx_daily_summary table.
    Returns (count, errors).
    """
    from app.services.idx_trading_summary import fetch_idx_trading_summary
    from app.models.idx_daily_summary import IdxDailySummary

    if target_date is None:
        target_date = date.today()

    rows = fetch_idx_trading_summary(target_date)
    if not rows:
        logger.warning(f"IDX snapshot: no data for {target_date}")
        return 0, [f"No data returned from IDX for {target_date}"]

    now = datetime.now(timezone.utc)
    count = 0
    errors = []

    for row in rows:
        if not row.get("ticker"):
            continue
        try:
            existing = (
                db.query(IdxDailySummary)
                .filter_by(date=target_date, ticker=row["ticker"])
                .first()
            )
            if existing:
                existing.name = row["name"]
                existing.previous = row["previous"]
                existing.open = row["open"]
                existing.high = row["high"]
                existing.low = row["low"]
                existing.close = row["close"]
                existing.change = row["change"]
                existing.change_pct = row["change_pct"]
                existing.volume = row["volume"]
                existing.nilai = row["nilai"]
                existing.frequency = row["frequency"]
                existing.foreign_buy = row["foreign_buy"]
                existing.foreign_sell = row["foreign_sell"]
                existing.snapshot_at = now
            else:
                db.add(IdxDailySummary(
                    date=target_date,
                    ticker=row["ticker"],
                    name=row["name"],
                    previous=row["previous"],
                    open=row["open"],
                    high=row["high"],
                    low=row["low"],
                    close=row["close"],
                    change=row["change"],
                    change_pct=row["change_pct"],
                    volume=row["volume"],
                    nilai=row["nilai"],
                    frequency=row["frequency"],
                    foreign_buy=row["foreign_buy"],
                    foreign_sell=row["foreign_sell"],
                    snapshot_at=now,
                ))
            count += 1
        except Exception as e:
            errors.append(f"{row['ticker']}: {e}")

    db.commit()
    logger.info(f"IDX snapshot {target_date}: {count} rows upserted, {len(errors)} errors")
    return count, errors


def backfill_idx_snapshots(db: Session, start: date, end: date) -> tuple[int, list]:
    """Backfill IDX snapshots for all weekdays in [start, end] range.
    Skips dates that already have data in DB.
    """
    from app.models.idx_daily_summary import IdxDailySummary

    # Get dates that already have data
    existing_dates = {
        r[0] for r in db.query(IdxDailySummary.date).distinct().all()
    }

    total = 0
    all_errors = []
    current = start
    while current <= end:
        if current.weekday() < 5:  # Mon-Fri only
            if current in existing_dates:
                logger.info(f"Skipping {current} — already in DB")
            else:
                logger.info(f"Backfilling {current}...")
                count, errors = snapshot_idx_to_db(db, current)
                total += count
                all_errors.extend(errors)
                time.sleep(0.5)  # be polite to IDX API
        current += timedelta(days=1)

    return total, all_errors
