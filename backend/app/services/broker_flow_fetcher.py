"""Fetch per-broker transaction data from IDX GetBrokerSummary via CF Worker proxy.

Data: for each (stock, broker) pair on a trading date:
  buy_lot, sell_lot, net_lot, buy_value, sell_value, net_value

Used for bandarmologi — detect accumulation/distribution by specific broker categories.

Broker categories:
  FOREIGN_HOUSES   — foreign institutional brokers (hard to manipulate)
  DOMESTIC_INST    — large domestic institutional brokers
  RETAIL_HEAVY     — brokers with mostly retail clients (noisy, avoid)

Strategy: a stock scores higher when FOREIGN_HOUSES or DOMESTIC_INST are
net buyers over 3-5 consecutive days, especially with low frequency (big lots).
"""
import logging
import time
from datetime import date, timedelta

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models.stock import Stock
from app.models.broker_flow import BrokerFlow

logger = logging.getLogger(__name__)

# ── Broker classification ─────────────────────────────────────────────────────
# Foreign institutional houses — most reliable "smart money" signal on IDX.
# These are foreign sell-side desks executing client (fund) orders.
FOREIGN_HOUSES = {
    "YU",   # CIMB Securities (foreign)
    "BK",   # JP Morgan Securities
    "DB",   # Deutsche Securities
    "CS",   # Credit Suisse
    "ZP",   # Kim Eng Securities (Maybank)
    "RX",   # Macquarie
    "KI",   # Clarkson Platou (formerly CLSA)
    "LG",   # Trimegah / foreign desk
    "DP",   # DBS Vickers
    "AZ",   # Morgan Stanley
    "PO",   # Bahana Sekuritas (BUMN, institutional)
}

# Large domestic institutional — BUMN brokers and big domestics.
# Less "clean" than foreign but still institutional.
DOMESTIC_INST = {
    "CC",   # Mandiri Sekuritas
    "OD",   # Mirae Asset Sekuritas
    "YP",   # Indo Premier Sekuritas (large retail+inst)
    "HP",   # MNC Sekuritas
    "GR",   # Panin Sekuritas
    "PG",   # Phintraco
    "XC",   # Citigroup (domestic desk)
    "ML",   # Merrill Lynch
}

# Minimum net_lot to store — filter out noise (tiny positions)
MIN_NET_LOT_ABS = 100   # at least 100 lots net difference to be worth storing


def _fetch_broker_summary_page(date_str: str, start: int, length: int) -> list[dict]:
    """Fetch one page of broker summary from CF Worker proxy."""
    proxy_url = getattr(settings, "IDX_PROXY_URL", "")
    if not proxy_url:
        logger.warning("IDX_PROXY_URL not set — broker flow fetch will fail on server")
        return []

    url = f"{proxy_url.rstrip('/')}?type=broker&date={date_str}&start={start}&length={length}"
    try:
        with httpx.Client(timeout=60) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
            return data.get("data", []) or []
    except Exception as e:
        logger.error(f"Broker summary fetch failed (start={start}): {e}")
        return []


def fetch_broker_flow(db: Session, target_date: date) -> tuple[int, list[str]]:
    """Fetch and store broker flow for all stocks on target_date.

    Only stores rows where abs(net_lot) >= MIN_NET_LOT_ABS to keep DB lean.
    Skips if data already exists for target_date (>100 rows).

    Returns (rows_upserted, errors).
    """
    # Skip if already done
    existing = db.query(func.count(BrokerFlow.id)).filter(
        BrokerFlow.date == target_date
    ).scalar()
    if existing and existing > 100:
        logger.info(f"Broker flow for {target_date} already exists ({existing} rows), skipping")
        return existing, []

    proxy_url = getattr(settings, "IDX_PROXY_URL", "")
    if not proxy_url:
        logger.warning("IDX_PROXY_URL not set — skipping broker flow fetch")
        return 0, ["IDX_PROXY_URL not configured"]

    date_str = target_date.strftime("%Y-%m-%d")
    logger.info(f"Fetching broker flow for {target_date} via CF Worker proxy")

    # Paginate — IDX returns up to 9999 per call; typical day ~15K-40K rows
    all_rows: list[dict] = []
    page_size = 9999
    start = 0
    while True:
        rows = _fetch_broker_summary_page(date_str, start, page_size)
        if not rows:
            break
        all_rows.extend(rows)
        if len(rows) < page_size:
            break
        start += page_size
        time.sleep(0.5)   # be polite to IDX

    if not all_rows:
        logger.warning(f"No broker data returned for {target_date}")
        return 0, []

    logger.info(f"Broker flow {target_date}: {len(all_rows)} raw rows from IDX")

    # Build ticker → stock_id map
    stocks = {s.ticker: s.id for s in db.query(Stock.ticker, Stock.id).all()}

    inserted = 0
    errors: list[str] = []

    for row in all_rows:
        ticker      = (row.get("StockCode") or "").strip().upper()
        broker_code = (row.get("BrokerCode") or "").strip().upper()
        if not ticker or not broker_code or ticker not in stocks:
            continue

        stock_id   = stocks[ticker]
        buy_lot    = int(row.get("BuyVolume")  or row.get("Buy")  or 0)
        sell_lot   = int(row.get("SellVolume") or row.get("Sell") or 0)
        net_lot    = buy_lot - sell_lot
        buy_value  = float(row.get("BuyValue")  or 0)
        sell_value = float(row.get("SellValue") or 0)
        net_value  = buy_value - sell_value

        # Skip noise
        if abs(net_lot) < MIN_NET_LOT_ABS:
            continue

        existing_row = db.query(BrokerFlow).filter(
            BrokerFlow.stock_id    == stock_id,
            BrokerFlow.date        == target_date,
            BrokerFlow.broker_code == broker_code,
        ).first()

        if existing_row:
            existing_row.buy_lot   = buy_lot
            existing_row.sell_lot  = sell_lot
            existing_row.net_lot   = net_lot
            existing_row.buy_value = buy_value
            existing_row.sell_value= sell_value
            existing_row.net_value = net_value
        else:
            db.add(BrokerFlow(
                stock_id    = stock_id,
                date        = target_date,
                broker_code = broker_code,
                buy_lot     = buy_lot,
                sell_lot    = sell_lot,
                net_lot     = net_lot,
                buy_value   = buy_value,
                sell_value  = sell_value,
                net_value   = net_value,
            ))
            inserted += 1

    try:
        db.commit()
        logger.info(f"Broker flow {target_date}: {inserted} new rows stored")
    except Exception as e:
        db.rollback()
        errors.append(str(e))
        logger.error(f"Broker flow DB commit failed: {e}")

    return inserted, errors


# ── Scoring helper (called from live_fetcher / signal scoring) ────────────────

def score_broker_accumulation(
    db: Session,
    stock_id: int,
    as_of_date: date,
    lookback_days: int = 5,
) -> tuple[float, str]:
    """Score broker accumulation for a stock. Returns (score 0-20, reason).

    Scoring:
      Foreign houses net buy streak:
        1d = 3,  2d = 7,  3d = 12,  4d+ = 17 pts
      Domestic institutional supporting:
        +3 pts if net buy same days
      Large single-day position (net_lot > 10x median):
        +3 pts (block trade detection)
      Max = 20 pts (capped)

    Returns (0, "no data") if no broker flow records found.
    """
    rows = (
        db.query(BrokerFlow)
        .filter(
            BrokerFlow.stock_id == stock_id,
            BrokerFlow.date     <= as_of_date,
            BrokerFlow.date     >= as_of_date - timedelta(days=lookback_days + 3),
        )
        .order_by(BrokerFlow.date.desc())
        .all()
    )

    if not rows:
        return 0.0, "no broker data"

    # Group by date → net_lot per category
    from collections import defaultdict
    date_foreign:  dict[date, int] = defaultdict(int)
    date_domestic: dict[date, int] = defaultdict(int)

    for r in rows:
        if r.broker_code in FOREIGN_HOUSES:
            date_foreign[r.date]  += r.net_lot or 0
        elif r.broker_code in DOMESTIC_INST:
            date_domestic[r.date] += r.net_lot or 0

    # Get sorted trading dates (most recent first)
    all_dates = sorted(set(date_foreign.keys()) | set(date_domestic.keys()), reverse=True)
    all_dates = [d for d in all_dates if d <= as_of_date][:lookback_days]

    if not all_dates:
        return 0.0, "no broker data in range"

    # Count consecutive foreign net-buy days (from most recent)
    streak = 0
    for d in all_dates:
        if date_foreign.get(d, 0) > 0:
            streak += 1
        else:
            break

    # Base score from streak
    if streak >= 4:
        base = 17.0
    elif streak == 3:
        base = 12.0
    elif streak == 2:
        base = 7.0
    elif streak == 1:
        base = 3.0
    else:
        base = 0.0

    # Domestic institutional supporting (+3 if same day as foreign buying)
    dom_bonus = 0.0
    if streak >= 1 and date_domestic.get(all_dates[0], 0) > 0:
        dom_bonus = 3.0

    # Block trade detection: latest day foreign net_lot > 10x avg of other days
    block_bonus = 0.0
    if len(all_dates) >= 2:
        latest_foreign = abs(date_foreign.get(all_dates[0], 0))
        other_avg = sum(abs(date_foreign.get(d, 0)) for d in all_dates[1:]) / (len(all_dates) - 1)
        if other_avg > 0 and latest_foreign > 10 * other_avg:
            block_bonus = 3.0

    total = min(base + dom_bonus + block_bonus, 20.0)

    reason_parts = []
    if streak > 0:
        reason_parts.append(f"foreign net-buy {streak}d streak")
    if dom_bonus > 0:
        reason_parts.append("domestic inst supporting")
    if block_bonus > 0:
        reason_parts.append("block trade detected")
    if not reason_parts:
        reason_parts.append(f"foreign net-sell (streak=0)")

    return total, ", ".join(reason_parts)
