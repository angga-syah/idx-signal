"""Broker flow API endpoints — daily Stockbit broksum data."""
import math
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, case, text

from app.api.deps import get_db
from app.models.broker_flow import BrokerFlow
from app.models.stock import Stock

router = APIRouter(prefix="/broker-flows", tags=["broker-flows"])

# ── helpers ───────────────────────────────────────────────────────────────────

def _resolve_dates(
    mode: str,
    start_date: Optional[date],
    end_date: Optional[date],
) -> tuple[date, date]:
    """Resolve (start, end) from mode or explicit dates."""
    today = date.today()
    if mode == "1d":
        # Latest available date
        return today - timedelta(days=1), today
    elif mode == "7d":
        return today - timedelta(days=7), today
    elif mode == "range" and start_date and end_date:
        return start_date, end_date
    # default: today-1
    return today - timedelta(days=1), today


def _fmt_val(v) -> Optional[float]:
    return round(float(v), 0) if v is not None else None


# ── endpoints ─────────────────────────────────────────────────────────────────

@router.get("/dates")
def get_available_dates(db: Session = Depends(get_db)):
    """Return distinct dates that have broker flow data, desc."""
    rows = (
        db.query(BrokerFlow.date)
        .filter(BrokerFlow.source.in_(["stockbit", "stockbit_daily"]))
        .distinct()
        .order_by(BrokerFlow.date.desc())
        .limit(90)
        .all()
    )
    return [r[0].isoformat() for r in rows]


@router.get("/summary/{ticker}")
def get_broker_summary(
    ticker: str,
    mode: str = Query("1d", pattern="^(1d|7d|range)$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    """Per-broker aggregated summary for a single stock over a date range.

    Returns one row per broker sorted by net position (biggest accumulator first).
    """
    ticker = ticker.upper()
    start, end = _resolve_dates(mode, start_date, end_date)

    rows = (
        db.query(
            BrokerFlow.broker_code,
            BrokerFlow.broker_type,
            func.sum(case((BrokerFlow.side == "buy",  BrokerFlow.net_value),  else_=0)).label("buy_value"),
            func.sum(case((BrokerFlow.side == "sell", BrokerFlow.net_value),  else_=0)).label("sell_value"),
            func.sum(case((BrokerFlow.side == "buy",  BrokerFlow.net_lot),    else_=0)).label("buy_lot"),
            func.sum(case((BrokerFlow.side == "sell", BrokerFlow.net_lot),    else_=0)).label("sell_lot"),
            func.sum(case((BrokerFlow.side == "buy",  BrokerFlow.freq),       else_=0)).label("buy_freq"),
            func.sum(case((BrokerFlow.side == "sell", BrokerFlow.freq),       else_=0)).label("sell_freq"),
            func.count(func.distinct(BrokerFlow.date)).label("days_active"),
        )
        .filter(
            BrokerFlow.ticker == ticker,
            BrokerFlow.date   >= start,
            BrokerFlow.date   <= end,
            BrokerFlow.source.in_(["stockbit", "stockbit_daily"]),
        )
        .group_by(BrokerFlow.broker_code, BrokerFlow.broker_type)
        .all()
    )

    result = []
    for r in rows:
        buy_v  = float(r.buy_value  or 0)
        sell_v = float(r.sell_value or 0)  # stored as negative in DB
        net_v  = buy_v + sell_v            # sell_v already negative → correct net
        buy_l  = int(r.buy_lot  or 0)
        sell_l = int(r.sell_lot or 0)      # stored as negative in DB
        net_l  = buy_l + sell_l            # sell_l already negative → correct net
        result.append({
            "broker_code":  r.broker_code,
            "broker_type":  r.broker_type or "",
            "net_value":    round(net_v, 0),
            "buy_value":    round(buy_v, 0),
            "sell_value":   round(abs(sell_v), 0),  # return as positive for display
            "net_lot":      net_l,
            "buy_lot":      buy_l,
            "sell_lot":     abs(sell_l),
            "buy_freq":     int(r.buy_freq  or 0),
            "sell_freq":    int(r.sell_freq or 0),
            "days_active":  int(r.days_active or 0),
        })

    # Sort: biggest net buyer first
    result.sort(key=lambda x: x["net_value"], reverse=True)

    # Aggregate totals
    total_asing_net = sum(r["net_value"] for r in result if r["broker_type"] == "Asing")
    total_lokal_net = sum(r["net_value"] for r in result if r["broker_type"] == "Lokal")
    total_pem_net   = sum(r["net_value"] for r in result if r["broker_type"] == "Pemerintah")
    n_net_buyers    = sum(1 for r in result if r["net_value"] > 0)
    n_net_sellers   = sum(1 for r in result if r["net_value"] < 0)

    # Get stock name
    stock = db.query(Stock).filter(Stock.ticker == ticker).first()

    return {
        "ticker":         ticker,
        "stock_name":     stock.name if stock else ticker,
        "start_date":     start.isoformat(),
        "end_date":       end.isoformat(),
        "mode":           mode,
        "n_net_buyers":   n_net_buyers,
        "n_net_sellers":  n_net_sellers,
        "total_asing_net": round(total_asing_net, 0),
        "total_lokal_net": round(total_lokal_net, 0),
        "total_pem_net":   round(total_pem_net, 0),
        "brokers":        result,
    }


@router.get("")
def list_broker_flows(
    mode: str        = Query("1d", pattern="^(1d|7d|range)$"),
    start_date: Optional[date] = None,
    end_date:   Optional[date] = None,
    ticker:     Optional[str]  = None,
    broker_type: Optional[str] = Query(None, pattern="^(Asing|Lokal|Pemerintah)$"),
    sort_by:    str = Query("net_value", pattern="^(net_value|ticker|buy_value|sell_value)$"),
    min_abs_value: float = Query(0, ge=0),
    page:       int = Query(1, ge=1),
    per_page:   int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Aggregated broker flow list — grouped by (ticker, broker_code) over the date range.

    Each row shows a broker's net position across all days in the window.
    """
    start, end = _resolve_dates(mode, start_date, end_date)

    q = (
        db.query(
            BrokerFlow.ticker,
            BrokerFlow.broker_code,
            BrokerFlow.broker_type,
            func.sum(case((BrokerFlow.side == "buy",  BrokerFlow.net_value), else_=0)).label("buy_value"),
            func.sum(case((BrokerFlow.side == "sell", BrokerFlow.net_value), else_=0)).label("sell_value"),
            func.sum(case((BrokerFlow.side == "buy",  BrokerFlow.net_lot),   else_=0)).label("buy_lot"),
            func.sum(case((BrokerFlow.side == "sell", BrokerFlow.net_lot),   else_=0)).label("sell_lot"),
            func.count(func.distinct(BrokerFlow.date)).label("days_active"),
        )
        .filter(
            BrokerFlow.date   >= start,
            BrokerFlow.date   <= end,
            BrokerFlow.source.in_(["stockbit", "stockbit_daily"]),
        )
        .group_by(BrokerFlow.ticker, BrokerFlow.broker_code, BrokerFlow.broker_type)
    )

    if ticker:
        q = q.filter(BrokerFlow.ticker == ticker.upper())
    if broker_type:
        q = q.filter(BrokerFlow.broker_type == broker_type)

    all_rows = q.all()

    # Compute net and filter
    items = []
    for r in all_rows:
        buy_v  = float(r.buy_value  or 0)
        sell_v = float(r.sell_value or 0)  # stored as negative
        net_v  = buy_v + sell_v            # sell_v already negative
        if abs(net_v) < min_abs_value:
            continue
        buy_l  = int(r.buy_lot  or 0)
        sell_l = int(r.sell_lot or 0)      # stored as negative
        items.append({
            "ticker":      r.ticker,
            "broker_code": r.broker_code,
            "broker_type": r.broker_type or "",
            "net_value":   round(net_v, 0),
            "buy_value":   round(buy_v, 0),
            "sell_value":  round(abs(sell_v), 0),
            "net_lot":     buy_l + sell_l,
            "days_active": int(r.days_active or 0),
        })

    # Sort
    reverse = sort_by in ("net_value", "buy_value", "sell_value")
    items.sort(key=lambda x: x[sort_by] if reverse else x[sort_by], reverse=reverse)

    # Pagination
    total  = len(items)
    pages  = max(1, math.ceil(total / per_page))
    offset = (page - 1) * per_page
    paged  = items[offset : offset + per_page]

    return {
        "start_date": start.isoformat(),
        "end_date":   end.isoformat(),
        "mode":       mode,
        "total":      total,
        "page":       page,
        "per_page":   per_page,
        "pages":      pages,
        "items":      paged,
    }


@router.get("/top-stocks")
def get_top_stocks(
    mode: str       = Query("1d", pattern="^(1d|7d|range)$"),
    start_date: Optional[date] = None,
    end_date:   Optional[date] = None,
    broker_type: Optional[str] = Query(None, pattern="^(Asing|Lokal|Pemerintah)$"),
    limit:      int = Query(30, ge=5, le=100),
    db: Session = Depends(get_db),
):
    """Top stocks by total Asing (or all broker) net buying — market overview."""
    start, end = _resolve_dates(mode, start_date, end_date)

    q = (
        db.query(
            BrokerFlow.ticker,
            func.sum(case((BrokerFlow.side == "buy",  BrokerFlow.net_value), else_=0)).label("buy_value"),
            func.sum(case((BrokerFlow.side == "sell", BrokerFlow.net_value), else_=0)).label("sell_value"),
        )
        .filter(
            BrokerFlow.date   >= start,
            BrokerFlow.date   <= end,
            BrokerFlow.source.in_(["stockbit", "stockbit_daily"]),
        )
        .group_by(BrokerFlow.ticker)
    )

    if broker_type:
        q = q.filter(BrokerFlow.broker_type == broker_type)

    rows = q.all()

    items = []
    for r in rows:
        buy_v = float(r.buy_value  or 0)
        sel_v = float(r.sell_value or 0)  # stored as negative
        net_v = buy_v + sel_v             # sel_v already negative
        items.append({
            "ticker":     r.ticker,
            "net_value":  round(net_v, 0),
            "buy_value":  round(buy_v, 0),
            "sell_value": round(abs(sel_v), 0),
        })

    # Top accumulators (net buy) and top distributors (net sell)
    items.sort(key=lambda x: x["net_value"], reverse=True)
    top_buy  = items[:limit]
    top_sell = sorted(items, key=lambda x: x["net_value"])[:limit]

    return {
        "start_date":  start.isoformat(),
        "end_date":    end.isoformat(),
        "broker_type": broker_type or "all",
        "top_buy":     top_buy,
        "top_sell":    top_sell,
    }
