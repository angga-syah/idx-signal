"""Fetch IDX TradingSummary via CF Worker proxy.

Supports historical dates via &date=YYYYMMDD parameter.
Cache: 5 min for today, 1 hour for historical dates.
"""
import json
import time
import logging
import urllib.request
from datetime import date as date_type

logger = logging.getLogger(__name__)

# Cache keyed by date string ("" = today)
_cache: dict[str, dict] = {}
_TTL_TODAY = 300       # 5 min for live data
_TTL_HISTORICAL = 3600  # 1 hour for historical (immutable)


def fetch_idx_trading_summary(target_date: date_type | None = None) -> list[dict]:
    """Return list of all IDX stock trading data for the given date (or today).

    Fields per stock:
      ticker, name, previous, open, high, low, close, change, change_pct,
      volume (lots), nilai (IDR), frequency, foreign_buy (lots), foreign_sell (lots), date
    """
    from app.config import settings

    today = date_type.today()
    is_today = target_date is None or target_date == today
    cache_key = "" if is_today else target_date.isoformat()
    ttl = _TTL_TODAY if is_today else _TTL_HISTORICAL

    now = time.time()
    cached = _cache.get(cache_key)
    if cached and now - cached.get("ts", 0) < ttl:
        return cached["data"]

    proxy_url = getattr(settings, "IDX_PROXY_URL", "").rstrip("/")
    if not proxy_url:
        logger.warning("IDX_PROXY_URL not configured — cannot fetch trading summary")
        return []

    # IDX date format: YYYYMMDD (no dashes)
    date_param = ""
    if not is_today and target_date:
        date_param = f"&date={target_date.strftime('%Y%m%d')}"

    url = f"{proxy_url}/?path=TradingSummary/GetStockSummary&length=9999&start=0{date_param}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read())

        rows = data.get("data", [])
        if not rows:
            logger.warning(f"IDX TradingSummary: empty response for {cache_key or 'today'}")
            return _cache.get(cache_key, {}).get("data", [])

        result = []
        for row in rows:
            ticker = (row.get("StockCode") or "").strip().upper()
            if not ticker:
                continue

            prev = float(row.get("Previous") or 0)
            change = float(row.get("Change") or 0)

            pct_raw = row.get("persen") or row.get("percentage")
            try:
                change_pct = float(pct_raw) if pct_raw is not None else (change / prev * 100 if prev > 0 else 0.0)
            except (ValueError, TypeError):
                change_pct = change / prev * 100 if prev > 0 else 0.0

            result.append({
                "ticker": ticker,
                "name": (row.get("StockName") or "").strip(),
                "previous": prev,
                "open": float(row.get("OpenPrice") or 0),
                "high": float(row.get("High") or 0),
                "low": float(row.get("Low") or 0),
                "close": float(row.get("Close") or 0),
                "change": change,
                "change_pct": round(change_pct, 2),
                "volume": int(row.get("Volume") or 0),      # lots
                "nilai": float(row.get("Value") or 0),      # actual IDR value
                "frequency": int(row.get("Frequency") or 0),
                "foreign_buy": int(row.get("ForeignBuy") or 0),
                "foreign_sell": int(row.get("ForeignSell") or 0),
                "date": str(row.get("Date") or today),
            })

        _cache[cache_key] = {"data": result, "ts": now}
        logger.info(f"IDX TradingSummary: {len(result)} stocks fetched for {cache_key or 'today'}")
        return result

    except Exception as e:
        logger.error(f"IDX TradingSummary fetch error ({cache_key or 'today'}): {e}")
        return _cache.get(cache_key, {}).get("data", [])


def get_idx_stock(ticker: str, target_date: date_type | None = None) -> dict | None:
    """Return IDX data for a single ticker."""
    data = fetch_idx_trading_summary(target_date)
    for row in data:
        if row["ticker"] == ticker:
            return row
    return None
