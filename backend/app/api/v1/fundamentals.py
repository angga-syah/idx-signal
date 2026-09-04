"""Fundamental Screener — score & rank IDX stocks by fundamental quality."""
import time
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.api.deps import get_db
from app.models.fundamental import FundamentalSnapshot
from app.models.stock import Stock, Sector

router = APIRouter(prefix="/fundamentals", tags=["fundamentals"])

# ── In-memory cache (rebuilt once per hour) ────────────────────────────────
_cache: dict = {"items": None, "ts": 0.0}
CACHE_TTL = 3600  # 1 hour


def invalidate_fundamental_cache():
    """Call this after a weekly fundamental fetch to force cache rebuild."""
    _cache["items"] = None
    _cache["ts"] = 0.0


# ── Scoring helpers ────────────────────────────────────────────────────────

def _score_pbv(v) -> int:
    if v is None or v <= 0: return 0
    if v < 1.0:  return 15
    if v < 1.5:  return 12
    if v < 2.0:  return 9
    if v < 3.0:  return 6
    if v < 5.0:  return 3
    return 0

def _score_per(v) -> int:
    if v is None or v <= 0: return 0
    if v < 8:   return 15
    if v < 12:  return 12
    if v < 15:  return 9
    if v < 20:  return 6
    if v < 30:  return 3
    return 0

def _score_yield(v) -> int:
    if v is None or v <= 0: return 0
    pct = v * 100 if v < 2 else v   # stored as decimal (0.0525) → convert to percent
    if pct >= 7:  return 20
    if pct >= 5:  return 16
    if pct >= 3:  return 12
    if pct >= 2:  return 8
    if pct >= 1:  return 4
    return 0

def _score_roe(v) -> int:
    if v is None: return 0
    pct = v * 100 if abs(v) < 2 else v  # stored as decimal (0.082) → convert to percent
    if pct >= 20:  return 10
    if pct >= 15:  return 8
    if pct >= 10:  return 6
    if pct >= 5:   return 3
    return 0

def _score_de(v) -> int:
    if v is None: return 4  # neutral when unknown
    if v < 0.3:  return 8
    if v < 0.5:  return 7
    if v < 1.0:  return 5
    if v < 2.0:  return 3
    if v < 3.0:  return 1
    return 0

def _score_piotroski(v) -> int:
    if v is None: return 0
    if v >= 8:  return 12
    if v >= 6:  return 9
    if v >= 4:  return 6
    if v >= 2:  return 3
    return 0

def _score_growth(v) -> int:
    if v is None: return 0
    pct = v * 100 if abs(v) < 5 else v  # handle decimal vs percent
    if pct >= 20:  return 10
    if pct >= 10:  return 8
    if pct >= 5:   return 6
    if pct > 0:    return 3
    return 0

def _grade(score: int) -> str:
    if score >= 80: return "Excellent"
    if score >= 60: return "Good"
    if score >= 40: return "Fair"
    return "Poor"

def _pct(v):
    if v is None: return None
    return round(v * 100, 2) if abs(v) < 5 else round(v, 2)


# ── Cache builder ──────────────────────────────────────────────────────────

def _build_cache(db: Session) -> list:
    """Query DB, compute scores for all stocks, return full list."""
    latest_sq = (
        db.query(
            FundamentalSnapshot.stock_id,
            func.max(FundamentalSnapshot.date).label("max_date"),
        )
        .group_by(FundamentalSnapshot.stock_id)
        .subquery()
    )

    rows = (
        db.query(FundamentalSnapshot, Stock, Sector)
        .join(latest_sq, (FundamentalSnapshot.stock_id == latest_sq.c.stock_id) &
                         (FundamentalSnapshot.date == latest_sq.c.max_date))
        .join(Stock, Stock.id == FundamentalSnapshot.stock_id)
        .join(Sector, Sector.id == Stock.sector_id, isouter=True)
        .filter(Stock.is_active == True)
        .all()
    )

    items = []
    for f, s, sec in rows:
        sv = _score_pbv(f.pbv) + _score_per(f.per)
        sd = _score_yield(f.dividend_yield)
        sq = _score_roe(f.roe) + _score_de(f.debt_to_equity) + _score_piotroski(f.piotroski_score)
        sg = _score_growth(f.revenue_growth) + _score_growth(f.earnings_growth)
        total = sv + sd + sq + sg

        items.append({
            # Identity
            "ticker":      s.ticker,
            "name":        s.name,
            "sector":      sec.name if sec else None,
            "sector_id":   s.sector_id,
            # Score
            "fund_score":       total,
            "grade":            _grade(total),
            "score_valuation":  sv,
            "score_dividend":   sd,
            "score_quality":    sq,
            "score_growth":     sg,
            # Valuation
            "per":         round(f.per, 2)        if f.per        else None,
            "pbv":         round(f.pbv, 2)        if f.pbv        else None,
            "forward_pe":  round(f.forward_pe, 2) if f.forward_pe else None,
            "eps":         round(f.eps, 2)         if f.eps        else None,
            # Dividend (stored as decimal — kept as-is, frontend multiplies ×100)
            "dividend_yield": round(f.dividend_yield, 4) if f.dividend_yield else None,
            # Quality (stored as decimal — kept as-is, frontend multiplies ×100)
            "roe":             round(f.roe, 4)             if f.roe             else None,
            "roa":             round(f.roa, 4)             if f.roa             else None,
            "debt_to_equity":  round(f.debt_to_equity, 2) if f.debt_to_equity  else None,
            "piotroski_score": f.piotroski_score,
            "profit_margin":   round(f.profit_margin, 4)   if f.profit_margin   else None,
            "operating_margin":round(f.operating_margin,4) if f.operating_margin else None,
            # Growth (normalized to percent)
            "revenue_growth":  _pct(f.revenue_growth),
            "earnings_growth": _pct(f.earnings_growth),
            # Meta
            "market_cap": f.market_cap,
            "beta":        round(f.beta, 2) if f.beta else None,
            "data_date":   f.date.isoformat() if f.date else None,
        })

    return items


def _get_all_items(db: Session) -> list:
    """Return cached scored list, rebuilding if stale (>1 hour)."""
    now = time.time()
    if _cache["items"] is not None and (now - _cache["ts"]) < CACHE_TTL:
        return _cache["items"]
    items = _build_cache(db)
    _cache["items"] = items
    _cache["ts"] = now
    return items


# ── Endpoint ───────────────────────────────────────────────────────────────

@router.get("/screener")
def get_fundamental_screener(
    sector_id: Optional[int] = None,
    min_score: Optional[int] = None,
    min_yield: Optional[float] = None,
    max_per: Optional[float] = None,
    max_pbv: Optional[float] = None,
    sort_by: str = Query(
        "fund_score",
        pattern="^(fund_score|ticker|per|pbv|dividend_yield|roe|piotroski_score|revenue_growth|earnings_growth|market_cap)$"
    ),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Return scored & ranked stocks. Full list cached in memory for 1 hour."""

    all_items = _get_all_items(db)

    # Filter (all in-memory, fast)
    filtered = []
    for item in all_items:
        if sector_id and item["sector_id"] != sector_id:
            continue
        if min_score and item["fund_score"] < min_score:
            continue
        if min_yield:
            dy = item["dividend_yield"]
            if dy is None: continue
            dy_pct = dy * 100 if dy < 2 else dy
            if dy_pct < min_yield: continue
        if max_per:
            per = item["per"]
            if per is not None and per > 0 and per > max_per: continue
        if max_pbv:
            pbv = item["pbv"]
            if pbv is not None and pbv > 0 and pbv > max_pbv: continue
        filtered.append(item)

    # Sort
    reverse = sort_dir == "desc"
    def sort_key(item):
        v = item.get(sort_by)
        if v is None:
            return (1, 0) if reverse else (1, 999_999_999)
        return (0, v)
    filtered.sort(key=sort_key, reverse=reverse)

    # Paginate
    total = len(filtered)
    pages = max(1, (total + per_page - 1) // per_page)
    start = (page - 1) * per_page
    page_items = filtered[start: start + per_page]

    return {
        "items": page_items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": pages,
    }
