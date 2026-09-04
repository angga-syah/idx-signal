"""Fetch net foreign flow data from IDX (idx.co.id) via Cloudflare Worker proxy.

IDX GetStockSummary returns ForeignBuy + ForeignSell for ALL stocks in one call.
Server IPs are blocked by Cloudflare bot protection on idx.co.id.
Solution: Cloudflare Worker proxy (runs on CF edge IPs, not blocked).

Setup: deploy docker/cf-worker/idx-proxy.js to Cloudflare Workers, then set:
  IDX_PROXY_URL=https://idx-proxy.YOUR-SUBDOMAIN.workers.dev
in backend/.env
"""
import logging
import time
from datetime import date, timedelta

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models.stock import Stock
from app.models.foreign_flow import ForeignFlow

logger = logging.getLogger(__name__)

IDX_DIRECT = "https://www.idx.co.id/primary/TradingSummary/GetStockSummary"


def _fetch_idx_summary(target_date: date) -> list[dict]:
    """Fetch all stocks' trading summary via CF Worker proxy or direct fallback."""
    date_str = target_date.strftime("%Y-%m-%d")
    proxy_url = getattr(settings, "IDX_PROXY_URL", "")

    if proxy_url:
        # Use Cloudflare Worker proxy
        url = f"{proxy_url.rstrip('/')}?date={date_str}"
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
                return data.get("data", []) or []
        except Exception as e:
            logger.error(f"CF Worker proxy failed for {date_str}: {e}")
            return []
    else:
        # Direct fetch (works on local dev, blocked on server by Cloudflare)
        params = {"start": 0, "length": 1000, "date": date_str}
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "application/json",
                "Referer": "https://www.idx.co.id/id/data-pasar/ringkasan-perdagangan/ringkasan-saham/",
            }
            with httpx.Client(timeout=30, headers=headers) as client:
                resp = client.get(IDX_DIRECT, params=params)
                resp.raise_for_status()
                data = resp.json()
                return data.get("data", []) or []
        except Exception as e:
            logger.error(f"IDX direct fetch failed for {date_str}: {e}")
            return []


def fetch_foreign_flow(db: Session, target_date: date) -> tuple[int, list[str]]:
    """Fetch and store net foreign flow for all stocks on a given trading date.

    Returns (rows_inserted, errors).
    """
    # Check if already fetched
    existing_count = db.query(func.count(ForeignFlow.id)).filter(
        ForeignFlow.date == target_date
    ).scalar()
    if existing_count and existing_count > 100:
        logger.info(f"Foreign flow for {target_date} already exists ({existing_count} rows), skipping")
        return existing_count, []

    proxy_url = getattr(settings, "IDX_PROXY_URL", "")
    if not proxy_url:
        logger.warning("IDX_PROXY_URL not set — foreign flow fetch will likely fail on server (Cloudflare blocks server IPs). Set IDX_PROXY_URL in .env to use CF Worker proxy.")

    logger.info(f"Fetching foreign flow from IDX for {target_date}")
    rows = _fetch_idx_summary(target_date)

    if not rows:
        logger.warning(f"No IDX data returned for {target_date} (market closed, weekend, or proxy not set?)")
        return 0, []

    # Build ticker → stock_id map
    stocks = {s.ticker: s.id for s in db.query(Stock.ticker, Stock.id).all()}

    inserted = 0
    errors = []

    for row in rows:
        ticker = (row.get("StockCode") or "").strip().upper()
        if not ticker or ticker not in stocks:
            continue

        stock_id = stocks[ticker]
        foreign_buy = int(row.get("ForeignBuy") or 0)
        foreign_sell = int(row.get("ForeignSell") or 0)
        net_foreign = foreign_buy - foreign_sell

        # Upsert
        existing = db.query(ForeignFlow).filter(
            ForeignFlow.stock_id == stock_id,
            ForeignFlow.date == target_date,
        ).first()

        if existing:
            existing.foreign_buy = foreign_buy
            existing.foreign_sell = foreign_sell
            existing.net_foreign = net_foreign
            existing.volume = int(row.get("Volume") or 0)
            existing.value = float(row.get("Value") or 0)
            existing.frequency = int(row.get("Frequency") or 0)
        else:
            db.add(ForeignFlow(
                stock_id=stock_id,
                date=target_date,
                foreign_buy=foreign_buy,
                foreign_sell=foreign_sell,
                net_foreign=net_foreign,
                volume=int(row.get("Volume") or 0),
                value=float(row.get("Value") or 0),
                frequency=int(row.get("Frequency") or 0),
            ))
            inserted += 1

    try:
        db.commit()
        logger.info(f"Foreign flow {target_date}: {inserted} inserted, {len(rows)} total rows from IDX")
    except Exception as e:
        db.rollback()
        logger.error(f"DB commit failed: {e}")
        errors.append(str(e))

    return inserted, errors


def fetch_foreign_flow_range(db: Session, start_date: date, end_date: date) -> tuple[int, list[str]]:
    """Fetch foreign flow for a date range (backfill)."""
    total = 0
    all_errors = []
    d = start_date
    while d <= end_date:
        if d.weekday() < 5:  # Skip weekends
            count, errs = fetch_foreign_flow(db, d)
            total += count
            all_errors.extend(errs)
            time.sleep(1.5)  # polite rate limit
        d += timedelta(days=1)
    return total, all_errors
