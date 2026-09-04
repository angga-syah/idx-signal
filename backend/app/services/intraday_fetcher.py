"""Fetch and store 5-minute OHLCV data for all active stocks.

Runs once after market close (~17:30 WIB). Keeps last 60 days.
Used for intraday chart display (not for live signal scoring).
"""
import logging
import time
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import yfinance as yf
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.stock import Stock
from app.models.intraday_price import IntradayPrice

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
BATCH_DELAY = 2.0
RETAIN_DAYS = 60


def fetch_intraday_prices(db: Session, target_date: date | None = None) -> tuple[int, list]:
    """Fetch 5-min OHLCV for all active stocks for target_date (default: today).

    Downloads via yfinance period="2d" interval="5m" to get today's full bars.
    Upserts into intraday_prices. Deletes rows older than RETAIN_DAYS.

    Returns (rows_inserted, errors).
    """
    if target_date is None:
        target_date = date.today()

    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    tickers = [s.ticker for s in stocks]
    ticker_to_id = {s.ticker: s.id for s in stocks}
    logger.info(f"fetch_intraday_prices: {len(tickers)} stocks for {target_date}")

    total_inserted = 0
    errors = []

    for i in range(0, len(tickers), BATCH_SIZE):
        batch = tickers[i:i + BATCH_SIZE]
        tickers_jk = [f"{t}.JK" for t in batch]
        batch_num = i // BATCH_SIZE + 1
        total_batches = (len(tickers) + BATCH_SIZE - 1) // BATCH_SIZE

        try:
            data = yf.download(
                " ".join(tickers_jk),
                period="2d",
                interval="5m",
                threads=True,
                progress=False,
                group_by="ticker",
                auto_adjust=True,
            )
            if data.empty:
                time.sleep(BATCH_DELAY)
                continue

            for ticker in batch:
                yf_ticker = f"{ticker}.JK"
                stock_id = ticker_to_id[ticker]
                try:
                    if len(batch) == 1:
                        td = data.copy()
                    else:
                        if yf_ticker not in data.columns.get_level_values(0):
                            continue
                        td = data[yf_ticker].copy()

                    td = td.dropna(subset=["Close"])
                    if td.empty:
                        continue

                    td.columns = [c.lower() for c in td.columns]

                    # Filter only target_date rows (index is UTC-aware)
                    if td.index.tzinfo is not None:
                        td_wib = td.tz_convert("Asia/Jakarta")
                    else:
                        td_wib = td.tz_localize("UTC").tz_convert("Asia/Jakarta")

                    day_rows = td_wib[td_wib.index.date == target_date]
                    if day_rows.empty:
                        continue

                    # Build rows to insert (store datetime as UTC naive)
                    rows = []
                    for ts, row in day_rows.iterrows():
                        # ts is timezone-aware (WIB), convert back to UTC for storage
                        dt_utc = ts.astimezone(timezone.utc).replace(tzinfo=None)
                        rows.append({
                            "stock_id": stock_id,
                            "datetime_utc": dt_utc,
                            "open": float(row["open"]),
                            "high": float(row["high"]),
                            "low": float(row["low"]),
                            "close": float(row["close"]),
                            "volume": int(row["volume"]),
                        })

                    if not rows:
                        continue

                    # Bulk upsert: overwrite existing candles with final EOD values
                    stmt = pg_insert(IntradayPrice).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["stock_id", "datetime_utc"],
                        set_={"open": stmt.excluded.open, "high": stmt.excluded.high,
                              "low": stmt.excluded.low, "close": stmt.excluded.close,
                              "volume": stmt.excluded.volume},
                    )
                    db.execute(stmt)
                    total_inserted += len(rows)

                except Exception as e:
                    errors.append(f"{ticker}: {e}")
                    continue

            db.commit()

        except Exception as e:
            logger.warning(f"Batch {batch_num}/{total_batches} failed: {e}")
            errors.append(f"batch_{batch_num}: {e}")
            db.rollback()

        logger.info(f"  Batch {batch_num}/{total_batches} done, inserted so far: {total_inserted}")
        if i + BATCH_SIZE < len(tickers):
            time.sleep(BATCH_DELAY)

    # Cleanup: delete rows older than RETAIN_DAYS
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=RETAIN_DAYS)
    deleted = db.query(IntradayPrice).filter(IntradayPrice.datetime_utc < cutoff).delete()
    db.commit()
    logger.info(f"Cleanup: deleted {deleted} rows older than {RETAIN_DAYS} days")

    logger.info(f"fetch_intraday_prices done: inserted={total_inserted}, errors={len(errors)}")
    return total_inserted, errors


def backfill_intraday_new_stocks(db: Session) -> tuple[int, list]:
    """Backfill 60-day 5-min intraday data for stocks that have no intraday records.

    Called automatically after sync_stocks adds new IPOs, or manually via job.
    yfinance supports max 60d lookback for 5-min interval.

    Returns (rows_inserted, errors).
    """
    from sqlalchemy import func

    # Find active stocks with ZERO intraday rows
    stocks_with_data = (
        db.query(IntradayPrice.stock_id)
        .group_by(IntradayPrice.stock_id)
        .having(func.count(IntradayPrice.id) > 0)
        .subquery()
    )
    new_stocks = (
        db.query(Stock)
        .filter(Stock.is_active == True)
        .filter(~Stock.id.in_(stocks_with_data))
        .all()
    )

    if not new_stocks:
        logger.info("backfill_intraday: no new stocks to backfill")
        return 0, []

    tickers     = [s.ticker for s in new_stocks]
    ticker_to_id = {s.ticker: s.id for s in new_stocks}
    logger.info(f"backfill_intraday: {len(tickers)} stocks need 60d backfill: {tickers[:10]}")

    total_inserted = 0
    errors = []

    for i in range(0, len(tickers), BATCH_SIZE):
        batch     = tickers[i:i + BATCH_SIZE]
        tickers_jk = [f"{t}.JK" for t in batch]

        try:
            data = yf.download(
                " ".join(tickers_jk),
                period="60d",
                interval="5m",
                threads=True,
                progress=False,
                group_by="ticker",
                auto_adjust=True,
            )
            if data.empty:
                time.sleep(BATCH_DELAY)
                continue

            for ticker in batch:
                yf_ticker  = f"{ticker}.JK"
                stock_id   = ticker_to_id[ticker]
                try:
                    td = data.copy() if len(batch) == 1 else (
                        data[yf_ticker].copy()
                        if hasattr(data.columns, "levels") and yf_ticker in data.columns.get_level_values(0)
                        else None
                    )
                    if td is None or td.empty:
                        continue

                    td = td.dropna(subset=["Close"])
                    td.columns = [c.lower() for c in td.columns]

                    if td.index.tzinfo is not None:
                        td_utc = td.tz_convert("UTC")
                    else:
                        td_utc = td.tz_localize("UTC")

                    # Guard: verify data is actually 5-min resolution.
                    # If yfinance falls back to daily (illiquid stocks), median gap
                    # between rows will be ~1 day — skip to avoid polluting intraday table.
                    if len(td_utc) >= 2:
                        gaps = td_utc.index.to_series().diff().dropna()
                        median_gap_min = gaps.median().total_seconds() / 60
                        if median_gap_min > 30:
                            logger.info(
                                f"  backfill_intraday {ticker}: skipped — "
                                f"data is {median_gap_min:.0f}m resolution, not 5m"
                            )
                            continue

                    rows = []
                    for ts, row in td_utc.iterrows():
                        dt_utc = ts.replace(tzinfo=None)
                        rows.append({
                            "stock_id":    stock_id,
                            "datetime_utc": dt_utc,
                            "open":  float(row["open"]),
                            "high":  float(row["high"]),
                            "low":   float(row["low"]),
                            "close": float(row["close"]),
                            "volume": int(row["volume"]),
                        })

                    if not rows:
                        continue

                    stmt = pg_insert(IntradayPrice).values(rows)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["stock_id", "datetime_utc"],
                        set_={"open": stmt.excluded.open, "high": stmt.excluded.high,
                              "low": stmt.excluded.low, "close": stmt.excluded.close,
                              "volume": stmt.excluded.volume},
                    )
                    db.execute(stmt)
                    total_inserted += len(rows)
                    logger.info(f"  backfill_intraday {ticker}: {len(rows)} rows")

                except Exception as e:
                    errors.append(f"{ticker}: {e}")

            db.commit()

        except Exception as e:
            logger.warning(f"backfill_intraday batch error: {e}")
            errors.append(f"batch_{i//BATCH_SIZE}: {e}")
            db.rollback()

        if i + BATCH_SIZE < len(tickers):
            time.sleep(BATCH_DELAY)

    logger.info(f"backfill_intraday done: {total_inserted} rows, {len(errors)} errors")
    return total_inserted, errors


def get_intraday_ohlcv(db: Session, stock_id: int, days: int = 5) -> list[dict]:
    """Query intraday_prices and return as list of {time, open, high, low, close, volume}.

    time = Unix timestamp (seconds, UTC) — compatible with lightweight-charts v4.

    days=1 → today's bars only (by WIB calendar date)
    days>1 → last N calendar days (by WIB date)
    """
    from zoneinfo import ZoneInfo
    now_wib = datetime.now(ZoneInfo("Asia/Jakarta"))
    today_wib = now_wib.date()

    if days == 1:
        # today only: filter by WIB calendar date
        # WIB = UTC+7, so today WIB starts at (today 00:00 WIB) = (today - 7h UTC)
        start_utc = datetime(today_wib.year, today_wib.month, today_wib.day, 0, 0, 0) - timedelta(hours=7)
        end_utc = start_utc + timedelta(hours=24)
        rows = (
            db.query(IntradayPrice)
            .filter(
                IntradayPrice.stock_id == stock_id,
                IntradayPrice.datetime_utc >= start_utc,
                IntradayPrice.datetime_utc < end_utc,
            )
            .order_by(IntradayPrice.datetime_utc.asc())
            .all()
        )
    else:
        # last N calendar days by WIB date
        start_date_wib = today_wib - timedelta(days=days - 1)
        start_utc = datetime(start_date_wib.year, start_date_wib.month, start_date_wib.day, 0, 0, 0) - timedelta(hours=7)
        rows = (
            db.query(IntradayPrice)
            .filter(
                IntradayPrice.stock_id == stock_id,
                IntradayPrice.datetime_utc >= start_utc,
            )
            .order_by(IntradayPrice.datetime_utc.asc())
            .all()
        )

    WIB_OFFSET = 7 * 3600  # Shift UTC → WIB so lightweight-charts displays market hours correctly
    result = []
    for r in rows:
        # Store is UTC naive; add WIB offset so chart axis shows "09:00-16:15" not "02:00-09:15"
        ts = int(r.datetime_utc.replace(tzinfo=timezone.utc).timestamp()) + WIB_OFFSET
        result.append({
            "time": ts,
            "open": r.open,
            "high": r.high,
            "low": r.low,
            "close": r.close,
            "volume": r.volume,
        })
    return result
