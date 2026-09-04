"""Dashboard API endpoints."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, case, and_

from app.api.deps import get_db
from app.models.stock import Stock, Sector
from app.models.price import DailyPrice
from app.models.signal import BuySignal
from app.schemas.dashboard import DashboardSummary, MoverResponse, SectorHeatmapItem

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/trading-dates")
def get_trading_dates(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    """Get all dates that have price data OR IDX snapshots, ordered desc."""
    from app.models.idx_daily_summary import IdxDailySummary

    # Combine DailyPrice dates + IdxDailySummary dates
    q1 = db.query(DailyPrice.date.label("date")).distinct()
    q2 = db.query(IdxDailySummary.date.label("date")).distinct()
    if start_date:
        q1 = q1.filter(DailyPrice.date >= start_date)
        q2 = q2.filter(IdxDailySummary.date >= start_date)
    if end_date:
        q1 = q1.filter(DailyPrice.date <= end_date)
        q2 = q2.filter(IdxDailySummary.date <= end_date)

    all_dates = set()
    for row in q1.order_by(DailyPrice.date.desc()).limit(500).all():
        all_dates.add(row[0])
    for row in q2.order_by(IdxDailySummary.date.desc()).limit(500).all():
        all_dates.add(row[0])

    dates = sorted(all_dates, reverse=True)[:500]
    return [d.isoformat() for d in dates]


@router.get("/signal-dates")
def get_signal_dates(db: Session = Depends(get_db)):
    """Get all dates that have buy signals, ordered desc."""
    dates = (
        db.query(BuySignal.signal_date)
        .distinct()
        .order_by(BuySignal.signal_date.desc())
        .all()
    )
    return [row[0].isoformat() for row in dates]


def _format_mc(mc):
    if not mc:
        return None
    if mc >= 1e12:
        return f"{mc / 1e12:.1f}T"
    if mc >= 1e9:
        return f"{mc / 1e9:.0f}B"
    return f"{mc / 1e6:.0f}M"


@router.get("/summary", response_model=DashboardSummary)
def dashboard_summary(
    target_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    if not target_date:
        target_date = db.query(func.max(BuySignal.signal_date)).scalar() or date.today()

    # Single query for all signal counts
    counts = db.query(
        func.count(BuySignal.id).label("total"),
        func.sum(case((BuySignal.confidence == "strong", 1), else_=0)).label("strong"),
        func.sum(case((BuySignal.confidence == "moderate", 1), else_=0)).label("moderate"),
    ).filter(BuySignal.signal_date == target_date).first()

    total_stocks = db.query(func.count(Stock.id)).filter(Stock.is_active == True).scalar()
    stocks_with_data = db.query(func.count(Stock.id)).filter(Stock.last_price_date.isnot(None)).scalar()

    return DashboardSummary(
        date=target_date,
        total_signals=counts.total or 0,
        strong_signals=int(counts.strong or 0),
        moderate_signals=int(counts.moderate or 0),
        total_stocks=total_stocks,
        stocks_with_data=stocks_with_data,
    )


@router.get("/movers", response_model=list[MoverResponse])
def get_movers(
    target_date: Optional[date] = None,
    mover_type: str = Query("gainer", pattern="^(gainer|loser|active)$"),
    sector_id: Optional[int] = None,
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    from app.models.idx_daily_summary import IdxDailySummary

    # Resolve target date
    if not target_date:
        # Use latest available date from idx_daily_summary or DailyPrice
        latest_idx = db.query(func.max(IdxDailySummary.date)).scalar()
        latest_price = db.query(func.max(DailyPrice.date)).scalar()
        if latest_idx and latest_price:
            target_date = max(latest_idx, latest_price)
        elif latest_idx:
            target_date = latest_idx
        elif latest_price:
            target_date = latest_price
        else:
            return []

    # ── Try idx_daily_summary first ──────────────────────────────────────
    ticker_sector = {
        s.ticker: s.sector_name
        for s in db.query(Stock.ticker, Sector.name.label("sector_name"))
            .join(Sector, Stock.sector_id == Sector.id)
            .filter(Stock.is_active == True).all()
    }
    ticker_sector_id = {
        s.ticker: s.sector_id
        for s in db.query(Stock.ticker, Stock.sector_id)
            .filter(Stock.is_active == True).all()
    }

    idx_query = db.query(IdxDailySummary).filter(IdxDailySummary.date == target_date)
    idx_rows = idx_query.all()

    if idx_rows:
        movers = []
        for row in idx_rows:
            if row.close <= 0 or row.volume <= 0:
                continue
            if sector_id and ticker_sector_id.get(row.ticker) != sector_id:
                continue
            movers.append(MoverResponse(
                rank=0,
                ticker=row.ticker,
                name=row.name or "",
                sector_name=ticker_sector.get(row.ticker, ""),
                previous=row.previous,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                change_pct=row.change_pct or 0,
                volume=row.volume,
                nilai=row.nilai,
                frequency=row.frequency,
                source="idx",
            ))
        if mover_type == "gainer":
            movers.sort(key=lambda m: m.change_pct, reverse=True)
        elif mover_type == "loser":
            movers.sort(key=lambda m: m.change_pct)
        else:
            movers.sort(key=lambda m: m.nilai or 0, reverse=True)
        for i, m in enumerate(movers[:limit], 1):
            m.rank = i
        return movers[:limit]

    # ── DB fallback (DailyPrice / yfinance) ──────────────────────────────
    query = (
        db.query(
            Stock.ticker, Stock.name, Sector.name.label("sector_name"),
            DailyPrice.open, DailyPrice.close, DailyPrice.high,
            DailyPrice.low, DailyPrice.volume,
        )
        .join(DailyPrice, Stock.id == DailyPrice.stock_id)
        .join(Sector, Stock.sector_id == Sector.id)
        .filter(DailyPrice.date == target_date, DailyPrice.open > 0)
    )
    if sector_id:
        query = query.filter(Stock.sector_id == sector_id)

    results = query.all()
    movers = []
    for r in results:
        change_pct = ((r.close - r.open) / r.open * 100) if r.open > 0 else 0
        nilai = float(r.close) * float(r.volume)
        movers.append(MoverResponse(
            rank=0, ticker=r.ticker, name=r.name, sector_name=r.sector_name,
            open=r.open, close=r.close, high=r.high, low=r.low,
            change_pct=round(change_pct, 2), volume=r.volume, nilai=nilai, source="db",
        ))

    if mover_type == "gainer":
        movers.sort(key=lambda m: m.change_pct, reverse=True)
    elif mover_type == "loser":
        movers.sort(key=lambda m: m.change_pct)
    else:
        movers.sort(key=lambda m: m.nilai or 0, reverse=True)
    for i, m in enumerate(movers[:limit], 1):
        m.rank = i
    return movers[:limit]


@router.get("/heatmap", response_model=list[SectorHeatmapItem])
def sector_heatmap(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    period: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    db: Session = Depends(get_db),
):
    from app.models.idx_daily_summary import IdxDailySummary
    from collections import defaultdict

    latest_date = db.query(func.max(DailyPrice.date)).scalar()
    latest_idx  = db.query(func.max(IdxDailySummary.date)).scalar()

    # Best available latest date across both sources
    best_latest = max(d for d in [latest_date, latest_idx] if d) if (latest_date or latest_idx) else None
    if not best_latest:
        return []

    if not end_date:
        end_date = best_latest

    # For daily period: use idx_daily_summary if it has data for end_date
    # (same-day data available after 17:00 snapshot — more reliable than comparing latest_date)
    idx_count_for_date = 0
    if period == "daily" and latest_idx is not None and latest_idx >= end_date:
        idx_count_for_date = (
            db.query(func.count(IdxDailySummary.id))
            .filter(IdxDailySummary.date == end_date)
            .scalar() or 0
        )
    use_idx = period == "daily" and idx_count_for_date > 0

    if use_idx:
        idx_rows = (
            db.query(IdxDailySummary, Stock, Sector)
            .join(Stock, Stock.ticker == IdxDailySummary.ticker)
            .join(Sector, Sector.id == Stock.sector_id)
            .filter(IdxDailySummary.date == end_date, Stock.is_active == True)
            .all()
        )
        sector_data = defaultdict(lambda: {"name": "", "slug": "", "changes": []})
        for idx, s, sec in idx_rows:
            if idx.change_pct is None:
                continue
            sd = sector_data[sec.id]
            sd["name"] = sec.name
            sd["slug"] = sec.slug
            sd["changes"].append((s.ticker, float(idx.change_pct)))
    else:
        if not start_date:
            if period == "daily":
                prev = (
                    db.query(DailyPrice.date)
                    .filter(DailyPrice.date < end_date)
                    .order_by(DailyPrice.date.desc())
                    .first()
                )
                start_date = prev[0] if prev else end_date - timedelta(days=1)
            elif period == "weekly":
                start_date = end_date - timedelta(days=7)
            else:
                start_date = end_date - timedelta(days=30)

        start_sub = (
            db.query(DailyPrice.stock_id, func.min(DailyPrice.date).label("min_date"))
            .filter(DailyPrice.date >= start_date, DailyPrice.date <= end_date)
            .group_by(DailyPrice.stock_id)
            .subquery()
        )
        start_prices = (
            db.query(DailyPrice.stock_id, DailyPrice.close.label("start_close"))
            .join(start_sub, and_(DailyPrice.stock_id == start_sub.c.stock_id,
                                  DailyPrice.date == start_sub.c.min_date))
            .subquery()
        )
        end_sub = (
            db.query(DailyPrice.stock_id, func.max(DailyPrice.date).label("max_date"))
            .filter(DailyPrice.date >= start_date, DailyPrice.date <= end_date)
            .group_by(DailyPrice.stock_id)
            .subquery()
        )
        end_prices = (
            db.query(DailyPrice.stock_id, DailyPrice.close.label("end_close"))
            .join(end_sub, and_(DailyPrice.stock_id == end_sub.c.stock_id,
                                DailyPrice.date == end_sub.c.max_date))
            .subquery()
        )
        rows = (
            db.query(
                Stock.id, Stock.ticker,
                Sector.id.label("sector_id"),
                Sector.name.label("sector_name"),
                Sector.slug.label("sector_slug"),
                start_prices.c.start_close,
                end_prices.c.end_close,
            )
            .join(Sector, Stock.sector_id == Sector.id)
            .join(start_prices, Stock.id == start_prices.c.stock_id)
            .join(end_prices, Stock.id == end_prices.c.stock_id)
            .filter(Stock.is_active == True, start_prices.c.start_close > 0)
            .all()
        )
        sector_data = defaultdict(lambda: {"name": "", "slug": "", "changes": []})
        for r in rows:
            pct = (r.end_close - r.start_close) / r.start_close * 100
            sd = sector_data[r.sector_id]
            sd["name"] = r.sector_name
            sd["slug"] = r.sector_slug
            sd["changes"].append((r.ticker, pct))

    result = []
    for sector_id, sd in sector_data.items():
        changes = sd["changes"]
        if not changes:
            continue

        avg_change = sum(c[1] for c in changes) / len(changes)
        advancers = sum(1 for c in changes if c[1] > 0)
        decliners = sum(1 for c in changes if c[1] < 0)

        changes.sort(key=lambda c: c[1], reverse=True)

        result.append(SectorHeatmapItem(
            sector_name=sd["name"],
            sector_slug=sd["slug"],
            avg_change_pct=round(avg_change, 2),
            stock_count=len(changes),
            advancers=advancers,
            decliners=decliners,
            top_gainer=changes[0][0],
            top_gainer_pct=round(changes[0][1], 2),
            top_loser=changes[-1][0],
            top_loser_pct=round(changes[-1][1], 2),
        ))

    result.sort(key=lambda x: x.avg_change_pct, reverse=True)
    return result
