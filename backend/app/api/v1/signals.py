"""Buy signal API endpoints."""
import math
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

from app.api.deps import get_db
from app.models.signal import BuySignal, SignalStrategyDetail, SignalTracking
from app.models.stock import Stock
from app.models.price import DailyPrice
from app.models.live_signal import LiveSignalLog
from app.schemas.signal import (
    SignalResponse, SignalListResponse, PerformanceSummary, DayPerf,
)

router = APIRouter(prefix="/signals", tags=["signals"])


def _format_mc(mc: int | None) -> str | None:
    if not mc:
        return None
    if mc >= 1e12:
        return f"{mc / 1e12:.1f}T"
    if mc >= 1e9:
        return f"{mc / 1e9:.0f}B"
    return f"{mc / 1e6:.0f}M"


def _signal_to_response(signal: BuySignal, news=None) -> SignalResponse:
    return SignalResponse(
        id=signal.id,
        stock_id=signal.stock_id,
        ticker=signal.stock.ticker,
        stock_name=signal.stock.name,
        sector_name=signal.stock.sector.name,
        signal_date=signal.signal_date,
        total_score=signal.total_score,
        technical_score=signal.technical_score,
        fundamental_score=signal.fundamental_score,
        risk_level=signal.risk_level,
        market_cap_category=signal.market_cap_category,
        confidence=signal.confidence,
        entry_price=signal.entry_price,
        stop_loss=signal.stop_loss,
        target_1=signal.target_1,
        target_2=signal.target_2,
        risk_reward_ratio=signal.risk_reward_ratio,
        close_price=signal.close_price,
        open_price=signal.open_price,
        volume_on_date=signal.volume_on_date,
        avg_volume_20d=signal.avg_volume_20d,
        market_cap=signal.market_cap,
        market_cap_display=_format_mc(signal.market_cap),
        tracking_status=signal.tracking_status,
        final_result=signal.final_result,
        strategy_details=signal.strategy_details,
        tracking=sorted(signal.tracking, key=lambda t: t.tracking_day),
        news_summary=news.summary if news else None,
        news_sentiment=news.sentiment if news else None,
    )


@router.get("/live")
def get_live_signals(db: Session = Depends(get_db)):
    """Return latest live signals from DB + scan metadata from cache."""
    from app.services.live_fetcher import get_live_cache, get_live_signals_from_db
    cache = get_live_cache()
    signals = get_live_signals_from_db(db)

    # last_updated: pakai cache jika ada, fallback ke DB timestamp
    last_updated = cache.get("last_updated")
    if not last_updated and signals:
        last_updated = signals[0].get("scanned_at")

    return {
        "signals": signals,
        "last_updated": last_updated,
        "status": cache["status"],
        "scanned": cache["scanned"],
        "candidates": cache["candidates"],
        "count": len(signals),
    }


@router.get("/live/history")
def get_live_history(
    date: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Return live signal history from DB. date param: YYYY-MM-DD, default today."""
    from app.services.live_fetcher import get_live_history
    from datetime import date as date_type
    date_filter = date_type.fromisoformat(date) if date else None
    rows = get_live_history(db, date_filter=date_filter)
    return {"history": rows, "count": len(rows)}


@router.get("/live/performance")
def live_signal_performance(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Performance stats for live signals + per-signal detail rows.

    Entry = first scan's close price (is_new=True rows).
    Outcome = D+1, D+3, D+5 daily closing prices.
    Returns: { summary stats, by_day, signals[] with entry/sl/tp/d1/d3/d5 }
    """
    # 1. Get all first-appearance rows (join Stock for name)
    q = (
        db.query(LiveSignalLog, Stock.name)
        .join(Stock, LiveSignalLog.stock_id == Stock.id)
        .filter(LiveSignalLog.is_new == True)
    )
    from datetime import datetime as _dt, date as _date, timedelta as _td
    if start_date:
        sd = _date.fromisoformat(start_date) if isinstance(start_date, str) else start_date
        q = q.filter(LiveSignalLog.scanned_at >= _dt.combine(sd, _dt.min.time()))
    if end_date:
        ed = _date.fromisoformat(end_date) if isinstance(end_date, str) else end_date
        q = q.filter(LiveSignalLog.scanned_at < _dt.combine(ed + _td(days=1), _dt.min.time()))
    entries = q.all()

    if not entries:
        return {
            "total_signals": 0, "completed_signals": 0,
            "overall_win_rate": 0.0, "avg_return_pct": 0.0,
            "by_day": [], "signals": [],
        }

    # 2. Deduplicate: one entry per (ticker, date)
    by_signal: dict[tuple, dict] = {}
    for row, stock_name in entries:
        sig_date = row.scanned_at.date()
        key = (row.ticker, sig_date)
        if key not in by_signal:
            by_signal[key] = {
                "ticker": row.ticker,
                "name": stock_name or "",
                "signal_date": sig_date,
                "entry_price": row.close,
                "stop_loss": row.stop_loss,
                "target_1": row.target_1,
                "score": row.total_score,
                "confidence": row.confidence,
            }

    # 3. Batch-load daily prices for all tickers after earliest signal date
    min_date = min(v["signal_date"] for v in by_signal.values())
    tickers_needed = list(set(v["ticker"] for v in by_signal.values()))

    price_rows = (
        db.query(DailyPrice, Stock.ticker)
        .join(Stock, DailyPrice.stock_id == Stock.id)
        .filter(Stock.ticker.in_(tickers_needed))
        .filter(DailyPrice.date > min_date)
        .order_by(Stock.ticker, DailyPrice.date.asc())
        .all()
    )

    prices_by_ticker: dict[str, list] = {}
    for price, ticker in price_rows:
        if ticker not in prices_by_ticker:
            prices_by_ticker[ticker] = []
        prices_by_ticker[ticker].append(price)

    # 4. Compute per-signal results + aggregate
    all_returns: dict[int, list[float]] = {1: [], 3: [], 5: []}
    completed = 0
    signal_rows = []

    for (ticker, sig_date), sig in by_signal.items():
        ticker_prices = [p for p in prices_by_ticker.get(ticker, []) if p.date > sig_date]
        ticker_prices.sort(key=lambda p: p.date)

        entry = sig["entry_price"]
        if entry <= 0:
            continue

        def _ret(idx: int):
            if len(ticker_prices) > idx:
                c = ticker_prices[idx].close
                return round(c, 2), round((c - entry) / entry * 100, 2)
            return None, None

        d1c, d1r = _ret(0)
        d3c, d3r = _ret(2)
        d5c, d5r = _ret(4)

        if d1r is not None: all_returns[1].append(d1r)
        if d3r is not None: all_returns[3].append(d3r)
        if d5r is not None:
            all_returns[5].append(d5r)
            completed += 1

        signal_rows.append({
            "ticker": ticker,
            "name": sig["name"],
            "signal_date": str(sig_date),
            "score": sig["score"],
            "confidence": sig["confidence"],
            "entry_price": entry,
            "stop_loss": sig["stop_loss"],
            "target_1": sig["target_1"],
            "d1_close": d1c, "d1_return": d1r,
            "d3_close": d3c, "d3_return": d3r,
            "d5_close": d5c, "d5_return": d5r,
        })

    signal_rows.sort(key=lambda x: (x["signal_date"], x["score"]), reverse=True)

    # 5. Aggregate by day
    by_day = []
    for day in [1, 3, 5]:
        returns = all_returns[day]
        if not returns:
            continue
        wr = sum(1 for r in returns if r > 0) / len(returns) * 100
        by_day.append({
            "day": day,
            "tracked": len(returns),
            "win_rate": round(wr, 1),
            "avg_return": round(sum(returns) / len(returns), 2),
            "best": round(max(returns), 2),
            "worst": round(min(returns), 2),
        })

    # Use best available day for overall stats (D+5 preferred, fallback D+3, D+1)
    ref_day = None
    for day in [5, 3, 1]:
        if all_returns.get(day):
            ref_day = day
            break
    ref_returns = all_returns.get(ref_day, []) if ref_day else []
    overall_wr = sum(1 for r in ref_returns if r > 0) / len(ref_returns) * 100 if ref_returns else 0.0
    avg_ret = sum(ref_returns) / len(ref_returns) if ref_returns else 0.0

    return {
        "total_signals": len(by_signal),
        "completed_signals": len(ref_returns),
        "overall_win_rate": round(overall_wr, 1),
        "avg_return_pct": round(avg_ret, 2),
        "ref_day": ref_day,
        "by_day": by_day,
        "signals": signal_rows,
    }


@router.get("", response_model=SignalListResponse)
def list_signals(
    signal_date: Optional[date] = None,
    min_score: float = Query(0, ge=0),
    max_score: float = Query(200, le=200),
    risk_level: Optional[str] = None,
    sector_id: Optional[int] = None,
    market_cap_category: Optional[str] = None,
    confidence: Optional[str] = None,
    sort_by: str = Query("total_score", pattern="^(total_score|ticker|signal_date|market_cap)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = (
        db.query(BuySignal)
        .join(Stock)
        .options(
            joinedload(BuySignal.stock).joinedload(Stock.sector),
            joinedload(BuySignal.strategy_details),
            joinedload(BuySignal.tracking),
        )
    )

    if signal_date:
        query = query.filter(BuySignal.signal_date == signal_date)
    else:
        # Default to latest date with signals
        latest = db.query(func.max(BuySignal.signal_date)).scalar()
        if latest:
            query = query.filter(BuySignal.signal_date == latest)

    query = query.filter(
        BuySignal.total_score >= min_score,
        BuySignal.total_score <= max_score,
    )

    if risk_level:
        query = query.filter(BuySignal.risk_level == risk_level)
    if sector_id:
        query = query.filter(Stock.sector_id == sector_id)
    if market_cap_category:
        query = query.filter(BuySignal.market_cap_category == market_cap_category)
    if confidence:
        query = query.filter(BuySignal.confidence == confidence)

    total = query.count()

    sort_col = getattr(BuySignal, sort_by, BuySignal.total_score)
    if sort_dir == "desc":
        query = query.order_by(sort_col.desc())
    else:
        query = query.order_by(sort_col.asc())

    pages = math.ceil(total / per_page) if total > 0 else 1
    items = query.offset((page - 1) * per_page).limit(per_page).all()

    # Batch load news within 7 days of signal_date (most recent per stock)
    from app.models.news_analysis import NewsAnalysis
    from datetime import timedelta
    news_date = signal_date or db.query(func.max(BuySignal.signal_date)).scalar()
    news_map: dict[int, NewsAnalysis] = {}
    if news_date and items:
        stock_ids = [s.stock_id for s in items]
        cutoff = news_date - timedelta(days=7)
        news_rows = db.query(NewsAnalysis).filter(
            NewsAnalysis.signal_date >= cutoff,
            NewsAnalysis.signal_date <= news_date,
            NewsAnalysis.stock_id.in_(stock_ids),
        ).order_by(NewsAnalysis.signal_date.desc()).all()
        # Keep only the most recent per stock
        for n in news_rows:
            if n.stock_id not in news_map:
                news_map[n.stock_id] = n

    return SignalListResponse(
        items=[_signal_to_response(s, news=news_map.get(s.stock_id)) for s in items],
        total=total,
        page=page,
        per_page=per_page,
        pages=pages,
    )


@router.get("/history", response_model=SignalListResponse)
def signal_history(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    ticker: Optional[str] = None,
    min_score: float = Query(0, ge=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = (
        db.query(BuySignal)
        .join(Stock)
        .options(
            joinedload(BuySignal.stock).joinedload(Stock.sector),
            joinedload(BuySignal.strategy_details),
            joinedload(BuySignal.tracking),
        )
    )

    if start_date:
        query = query.filter(BuySignal.signal_date >= start_date)
    if end_date:
        query = query.filter(BuySignal.signal_date <= end_date)
    if ticker:
        query = query.filter(Stock.ticker == ticker.upper())
    if min_score > 0:
        query = query.filter(BuySignal.total_score >= min_score)

    total = query.count()
    pages = math.ceil(total / per_page) if total > 0 else 1
    items = query.order_by(BuySignal.signal_date.desc(), BuySignal.total_score.desc()).offset((page - 1) * per_page).limit(per_page).all()

    # Batch load news for the date range of these signals
    from app.models.news_analysis import NewsAnalysis
    from datetime import timedelta
    news_map: dict[int, NewsAnalysis] = {}
    if items:
        stock_ids = [s.stock_id for s in items]
        min_sig_date = min(s.signal_date for s in items)
        max_sig_date = max(s.signal_date for s in items)
        news_rows = db.query(NewsAnalysis).filter(
            NewsAnalysis.signal_date >= min_sig_date - timedelta(days=7),
            NewsAnalysis.signal_date <= max_sig_date,
            NewsAnalysis.stock_id.in_(stock_ids),
        ).order_by(NewsAnalysis.signal_date.desc()).all()
        for n in news_rows:
            if n.stock_id not in news_map:
                news_map[n.stock_id] = n

    return SignalListResponse(
        items=[_signal_to_response(s, news=news_map.get(s.stock_id)) for s in items],
        total=total, page=page, per_page=per_page, pages=pages,
    )


@router.get("/performance", response_model=PerformanceSummary)
def signal_performance(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    day: int = 5,
    confidence: Optional[str] = None,
    db: Session = Depends(get_db),
):
    # Get all signals in range
    sig_query = db.query(BuySignal)
    if start_date:
        sig_query = sig_query.filter(BuySignal.signal_date >= start_date)
    if end_date:
        sig_query = sig_query.filter(BuySignal.signal_date <= end_date)
    if confidence:
        sig_query = sig_query.filter(BuySignal.confidence == confidence)

    total_all = sig_query.count()
    # Count signals that have D+30 tracking filled (tracking_status field is never updated)
    completed_filters = [SignalTracking.tracking_day == 30, SignalTracking.is_filled == True]
    if start_date:
        completed_filters.append(BuySignal.signal_date >= start_date)
    if end_date:
        completed_filters.append(BuySignal.signal_date <= end_date)
    if confidence:
        completed_filters.append(BuySignal.confidence == confidence)
    completed_count = (
        db.query(func.count(SignalTracking.id.distinct()))
        .join(BuySignal, SignalTracking.signal_id == BuySignal.id)
        .filter(*completed_filters)
    ).scalar() or 0

    # Per-day performance using direct tracking query
    track_query = (
        db.query(SignalTracking)
        .join(BuySignal)
        .filter(SignalTracking.is_filled == True)
    )
    if start_date:
        track_query = track_query.filter(BuySignal.signal_date >= start_date)
    if end_date:
        track_query = track_query.filter(BuySignal.signal_date <= end_date)
    if confidence:
        track_query = track_query.filter(BuySignal.confidence == confidence)

    all_tracking = track_query.all()

    by_day = []
    for d in [1, 3, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90]:
        d_entries = [t for t in all_tracking if t.tracking_day == d and t.price_change_pct is not None]
        if not d_entries:
            continue
        returns = [t.price_change_pct for t in d_entries]
        wr = sum(1 for r in returns if r > 0) / len(returns) * 100
        by_day.append(DayPerf(
            day=d,
            tracked=len(d_entries),
            win_rate=round(wr, 1),
            avg_return=round(sum(returns) / len(returns), 2),
            best=round(max(returns), 2),
            worst=round(min(returns), 2),
        ))

    # Overall stats from selected day
    day_entries = [t for t in all_tracking if t.tracking_day == day and t.price_change_pct is not None]
    if day_entries:
        day_returns = [t.price_change_pct for t in day_entries]
        overall_wr = sum(1 for r in day_returns if r > 0) / len(day_returns) * 100
        avg_return = sum(day_returns) / len(day_returns)
    else:
        overall_wr = 0
        avg_return = 0

    # Per-date breakdown: group D+N tracking by signal_date via JOIN
    from collections import defaultdict
    date_groups: dict = defaultdict(list)
    dn_rows = (
        db.query(SignalTracking.price_change_pct, BuySignal.signal_date)
        .join(BuySignal, SignalTracking.signal_id == BuySignal.id)
        .filter(SignalTracking.tracking_day == day, SignalTracking.is_filled == True,
                SignalTracking.price_change_pct.isnot(None))
    )
    if start_date:
        dn_rows = dn_rows.filter(BuySignal.signal_date >= start_date)
    if end_date:
        dn_rows = dn_rows.filter(BuySignal.signal_date <= end_date)
    if confidence:
        dn_rows = dn_rows.filter(BuySignal.confidence == confidence)
    for pct, sig_date in dn_rows.all():
        date_groups[str(sig_date)].append(pct)

    by_date = []
    for dt in sorted(date_groups.keys(), reverse=True):
        rets = date_groups[dt]
        if not rets:
            continue
        wr = sum(1 for r in rets if r > 0) / len(rets) * 100
        by_date.append({
            "date": dt,
            "count": len(rets),
            "win_rate": round(wr, 1),
            "avg_return": round(sum(rets) / len(rets), 2),
            "best": round(max(rets), 1),
            "worst": round(min(rets), 1),
        })

    return PerformanceSummary(
        total_signals=total_all,
        completed_signals=completed_count,
        overall_win_rate=round(overall_wr, 1),
        avg_return_pct=round(avg_return, 2),
        by_day=by_day,
        by_date=by_date,
    )


# ─── Radar / Monitoring ──────────────────────────────────────────────────────

@router.get("/radar/dates")
def get_radar_dates(db: Session = Depends(get_db)):
    """Distinct dates where any signal exists (newest first, last 90 days)."""
    from sqlalchemy import text
    rows = db.execute(text("""
        SELECT DISTINCT signal_date::date AS d FROM buy_signals
        UNION
        SELECT DISTINCT DATE(scanned_at) AS d FROM live_signal_logs
        UNION
        SELECT DISTINCT signal_date::date AS d FROM accumulation_signals
        UNION
        SELECT DISTINCT signal_date::date AS d FROM prepump_signals
        UNION
        SELECT DISTINCT scan_date AS d FROM ara_signals
        ORDER BY d DESC
        LIMIT 90
    """)).fetchall()
    return [str(r[0]) for r in rows]


@router.get("/radar")
def get_radar(
    signal_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    """
    Per-date signal convergence radar.
    Returns stocks that appear in ≥2 strategy buckets.
    Buckets: BS/Live (same strategy = 1 bucket), Acc, Pre-pump.
    """
    from app.models.accumulation import AccumulationSignal
    from app.models.prepump_signal import PrepumpSignal
    from app.models.ara_signal import AraSignal
    from sqlalchemy import cast, Date as SADate

    if signal_date is None:
        from sqlalchemy import text
        row = db.execute(text("""
            SELECT MAX(d) FROM (
                SELECT MAX(signal_date) AS d FROM buy_signals
                UNION ALL
                SELECT MAX(DATE(scanned_at)) FROM live_signal_logs
                UNION ALL
                SELECT MAX(signal_date) FROM accumulation_signals
                UNION ALL
                SELECT MAX(signal_date) FROM prepump_signals
                UNION ALL
                SELECT MAX(scan_date) FROM ara_signals
            ) x
        """)).fetchone()
        if row and row[0]:
            signal_date = row[0]
        else:
            return {"date": None, "stocks": []}

    bs_ids = {
        r.stock_id
        for r in db.query(BuySignal.stock_id)
        .filter(BuySignal.signal_date == signal_date)
        .all()
    }

    live_ids = {
        r.stock_id
        for r in db.query(LiveSignalLog.stock_id)
        .filter(cast(LiveSignalLog.scanned_at, SADate) == signal_date)
        .all()
    }

    acc_ids = {
        r.stock_id
        for r in db.query(AccumulationSignal.stock_id)
        .filter(AccumulationSignal.signal_date == signal_date)
        .all()
    }

    pp_ids = {
        r.stock_id
        for r in db.query(PrepumpSignal.stock_id)
        .filter(PrepumpSignal.signal_date == signal_date)
        .all()
    }

    ara_ids = {
        r.stock_id
        for r in db.query(AraSignal.stock_id)
        .filter(
            AraSignal.scan_date == signal_date,
            AraSignal.confidence.in_(["high", "medium"]),
        )
        .all()
    }

    bs_live_ids = bs_ids | live_ids
    all_ids = bs_live_ids | acc_ids | pp_ids | ara_ids

    results = []
    for stock_id in all_ids:
        buckets = []
        if stock_id in bs_live_ids:
            if stock_id in bs_ids and stock_id in live_ids:
                buckets.append("bs+live")
            elif stock_id in bs_ids:
                buckets.append("bs")
            else:
                buckets.append("live")
        if stock_id in acc_ids:
            buckets.append("acc")
        if stock_id in pp_ids:
            buckets.append("prepump")
        if stock_id in ara_ids:
            buckets.append("ara")

        if len(buckets) < 2:
            continue

        results.append({"stock_id": stock_id, "buckets": buckets})

    if not results:
        return {"date": str(signal_date), "stocks": []}

    stock_map = {
        s.id: s
        for s in db.query(Stock)
        .filter(Stock.id.in_([r["stock_id"] for r in results]))
        .all()
    }

    def best_score(model, id_set, date_field, date_val):
        if not id_set:
            return {}
        rows = (
            db.query(model.stock_id, func.max(model.total_score))
            .filter(
                model.stock_id.in_(id_set),
                getattr(model, date_field) == date_val,
            )
            .group_by(model.stock_id)
            .all()
        )
        return {r[0]: round(float(r[1]), 1) for r in rows}

    result_ids = {r["stock_id"] for r in results}
    bs_scores  = best_score(BuySignal, bs_ids & result_ids, "signal_date", signal_date)
    acc_scores = best_score(AccumulationSignal, acc_ids & result_ids, "signal_date", signal_date)
    pp_scores  = best_score(PrepumpSignal, pp_ids & result_ids, "signal_date", signal_date)

    ara_scores: dict = {}
    ara_res = result_ids & ara_ids
    if ara_res:
        rows = (
            db.query(AraSignal.stock_id, func.max(AraSignal.total_score))
            .filter(
                AraSignal.stock_id.in_(ara_res),
                AraSignal.scan_date == signal_date,
            )
            .group_by(AraSignal.stock_id)
            .all()
        )
        ara_scores = {r[0]: round(float(r[1]), 1) for r in rows}

    live_scores: dict = {}
    live_res = result_ids & live_ids
    if live_res:
        rows = (
            db.query(LiveSignalLog.stock_id, func.max(LiveSignalLog.total_score))
            .filter(
                LiveSignalLog.stock_id.in_(live_res),
                cast(LiveSignalLog.scanned_at, SADate) == signal_date,
            )
            .group_by(LiveSignalLog.stock_id)
            .all()
        )
        live_scores = {r[0]: round(float(r[1]), 1) for r in rows}

    out = []
    for r in results:
        sid = r["stock_id"]
        s = stock_map.get(sid)
        if not s:
            continue
        signals_detail = {}
        if "bs" in r["buckets"] or "bs+live" in r["buckets"]:
            signals_detail["bs"] = bs_scores.get(sid)
        if "live" in r["buckets"] or "bs+live" in r["buckets"]:
            signals_detail["live"] = live_scores.get(sid)
        if "acc" in r["buckets"]:
            signals_detail["acc"] = acc_scores.get(sid)
        if "prepump" in r["buckets"]:
            signals_detail["prepump"] = pp_scores.get(sid)
        if "ara" in r["buckets"]:
            signals_detail["ara"] = ara_scores.get(sid)

        out.append({
            "ticker":       s.ticker,
            "stock_name":   s.name,
            "sector":       s.sector.name if s.sector else None,
            "buckets":      r["buckets"],
            "bucket_count": len(r["buckets"]),
            "signals":      signals_detail,
        })

    out.sort(key=lambda x: (-x["bucket_count"], x["ticker"]))

    return {"date": str(signal_date), "stocks": out}


@router.get("/{signal_id}", response_model=SignalResponse)
def get_signal(signal_id: int, db: Session = Depends(get_db)):
    signal = (
        db.query(BuySignal)
        .options(
            joinedload(BuySignal.stock).joinedload(Stock.sector),
            joinedload(BuySignal.strategy_details),
            joinedload(BuySignal.tracking),
        )
        .filter(BuySignal.id == signal_id)
        .first()
    )
    if not signal:
        raise HTTPException(status_code=404, detail="Signal not found")
    return _signal_to_response(signal)


# ── Risk Management ──────────────────────────────────────────────────────────

@router.get("/risk/position-size")
def get_position_size(
    entry_price:    float = Query(..., gt=0),
    stop_loss:      float = Query(..., gt=0),
    portfolio_value: float = Query(..., gt=0),
    risk_pct:       Optional[float] = Query(None, gt=0, lt=0.1),
    db: Session = Depends(get_db),
):
    """Calculate safe position size using fixed-fractional risk management.

    Returns suggested lots, IDR value, % of portfolio, and risk amount.
    Accounts for recent portfolio health (SL hit rate).
    """
    from app.services.risk_manager import calculate_position_size, get_portfolio_health

    health  = get_portfolio_health(db)
    eff_risk = risk_pct if risk_pct else health["adjusted_risk"]
    sizing   = calculate_position_size(entry_price, stop_loss, portfolio_value, eff_risk)

    return {
        **sizing,
        "portfolio_health": health,
        "effective_risk_pct": round(eff_risk * 100, 2),
    }


@router.get("/risk/portfolio-health")
def get_portfolio_health_endpoint(db: Session = Depends(get_db)):
    """Return portfolio health based on recent signal SL hit rate."""
    from app.services.risk_manager import get_portfolio_health
    from app.utils.ihsg_regime import get_ihsg_regime

    health = get_portfolio_health(db)
    is_bullish, regime, ihsg_close, ema50 = get_ihsg_regime()

    return {
        **health,
        "ihsg_regime": regime,
        "ihsg_close":  ihsg_close,
        "ema50":       ema50,
        "signals_blocked": not is_bullish,
    }


# ── Pre-pump signals ──────────────────────────────────────────────────────────

@router.get("/prepump/dates")
def get_prepump_dates(db: Session = Depends(get_db)):
    """Get all dates that have prepump signals, ordered desc."""
    from app.models.prepump_signal import PrepumpSignal
    dates = (
        db.query(PrepumpSignal.signal_date)
        .distinct()
        .order_by(PrepumpSignal.signal_date.desc())
        .all()
    )
    return [row[0].isoformat() for row in dates]


@router.get("/prepump/list")
def list_prepump_signals(
    signal_date: Optional[date] = None,
    confidence:  Optional[str]  = None,
    page:      int = Query(1, ge=1),
    per_page:  int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Return pre-pump accumulation signals (smart money detected BEFORE breakout)."""
    from app.models.prepump_signal import PrepumpSignal
    import math

    query = db.query(PrepumpSignal).join(Stock)

    if signal_date:
        query = query.filter(PrepumpSignal.signal_date == signal_date)
    else:
        latest = db.query(func.max(PrepumpSignal.signal_date)).scalar()
        if latest:
            query = query.filter(PrepumpSignal.signal_date == latest)

    if confidence:
        query = query.filter(PrepumpSignal.confidence == confidence)

    total = query.count()
    pages = math.ceil(total / per_page) if total > 0 else 1
    items = (
        query.order_by(PrepumpSignal.total_score.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return {
        "total":    total,
        "page":     page,
        "per_page": per_page,
        "pages":    pages,
        "items": [
            {
                "id":                   p.id,
                "ticker":               p.stock.ticker,
                "stock_name":           p.stock.name,
                "signal_date":          p.signal_date,
                "total_score":          p.total_score,
                "confidence":           p.confidence,
                "asing_streak":         p.asing_streak,
                "bandar_accdist":       p.bandar_accdist,
                "stockbit_score":       p.stockbit_score,
                "number_broker_buysell": p.number_broker_buysell,
                "price_range_5d_pct":   p.price_range_5d_pct,
                "volume_trend":         p.volume_trend,
                "above_ma20":           p.above_ma20,
                "entry_price":          p.entry_price,
                "stop_loss":            p.stop_loss,
                "target_1":             p.target_1,
                "target_2":             p.target_2,
                "has_broken_out":       p.has_broken_out,
                "breakout_pct":         p.breakout_pct,
            }
            for p in items
        ],
    }


@router.get("/prepump/performance")
def get_prepump_performance(
    start_date: Optional[date] = None,
    end_date:   Optional[date] = None,
    confidence: Optional[str]  = None,
    db: Session = Depends(get_db),
):
    """Performance stats for pre-pump signals: D+5, D+10, D+20, D+30 forward returns."""
    from app.models.prepump_signal import PrepumpSignal

    q = db.query(PrepumpSignal).join(Stock)
    if start_date:
        q = q.filter(PrepumpSignal.signal_date >= start_date)
    if end_date:
        q = q.filter(PrepumpSignal.signal_date <= end_date)
    if confidence:
        q = q.filter(PrepumpSignal.confidence == confidence)

    signals = q.order_by(PrepumpSignal.signal_date.desc()).all()

    HOLD_DAYS = [5, 10, 20, 30]

    def get_forward_close(stock_id: int, sig_date: date, hold_days: int):
        rows = (
            db.query(DailyPrice.date, DailyPrice.close)
            .filter(DailyPrice.stock_id == stock_id, DailyPrice.date > sig_date)
            .order_by(DailyPrice.date.asc())
            .limit(hold_days + 5)
            .all()
        )
        if len(rows) >= hold_days:
            return float(rows[hold_days - 1].close)
        return None

    rows_out = []
    all_returns: dict[int, list] = {d: [] for d in HOLD_DAYS}

    for p in signals:
        entry = float(p.entry_price) if p.entry_price else None
        if not entry or entry <= 0:
            continue

        row: dict = {
            "id":           p.id,
            "ticker":       p.stock.ticker,
            "stock_name":   p.stock.name,
            "signal_date":  str(p.signal_date),
            "confidence":   p.confidence,
            "total_score":  p.total_score,
            "entry_price":  entry,
            "asing_streak": p.asing_streak,
            "bandar_accdist": p.bandar_accdist,
            "has_broken_out": p.has_broken_out,
            "breakout_pct":   p.breakout_pct,
        }

        for d in HOLD_DAYS:
            fwd = get_forward_close(p.stock_id, p.signal_date, d)
            ret = round((fwd - entry) / entry * 100, 2) if fwd else None
            row[f"d{d}_close"]  = fwd
            row[f"d{d}_return"] = ret
            if ret is not None:
                all_returns[d].append(ret)

        rows_out.append(row)

    by_day = []
    for d in HOLD_DAYS:
        rets = all_returns[d]
        if not rets:
            by_day.append({"day": d, "tracked": 0, "win_rate": 0, "avg_return": 0, "best": 0, "worst": 0})
            continue
        wr = round(sum(1 for r in rets if r > 0) / len(rets) * 100, 1)
        by_day.append({
            "day":        d,
            "tracked":    len(rets),
            "win_rate":   wr,
            "avg_return": round(sum(rets) / len(rets), 2),
            "best":       round(max(rets), 2),
            "worst":      round(min(rets), 2),
        })

    ref = next((b for b in reversed(by_day) if b["tracked"] >= 5), by_day[0] if by_day else None)

    return {
        "total_signals":    len(rows_out),
        "overall_win_rate": ref["win_rate"] if ref else 0,
        "avg_return_pct":   ref["avg_return"] if ref else 0,
        "ref_day":          ref["day"] if ref else 5,
        "by_day":           by_day,
        "signals":          rows_out,
    }


@router.get("/prepump/{ticker}")
def get_prepump_ticker_history(
    ticker: str,
    db: Session = Depends(get_db),
):
    """Return all prepump signals for a specific ticker, newest first."""
    from app.models.prepump_signal import PrepumpSignal

    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Ticker not found")

    items = (
        db.query(PrepumpSignal)
        .filter(PrepumpSignal.stock_id == stock.id)
        .order_by(PrepumpSignal.signal_date.desc())
        .all()
    )

    # latest price
    latest_price = (
        db.query(DailyPrice)
        .filter(DailyPrice.stock_id == stock.id)
        .order_by(DailyPrice.date.desc())
        .first()
    )

    return {
        "ticker":      stock.ticker,
        "stock_name":  stock.name,
        "sector":      stock.sector.name if stock.sector else None,
        "latest_price": latest_price.close if latest_price else None,
        "latest_date":  latest_price.date if latest_price else None,
        "signals": [
            {
                "id":                    p.id,
                "signal_date":           p.signal_date,
                "total_score":           p.total_score,
                "confidence":            p.confidence,
                "asing_streak":          p.asing_streak,
                "bandar_accdist":        p.bandar_accdist,
                "stockbit_score":        p.stockbit_score,
                "number_broker_buysell": p.number_broker_buysell,
                "price_range_5d_pct":    p.price_range_5d_pct,
                "volume_trend":          p.volume_trend,
                "above_ma20":            p.above_ma20,
                "atr_pct":               p.atr_pct,
                "entry_price":           p.entry_price,
                "stop_loss":             p.stop_loss,
                "target_1":              p.target_1,
                "target_2":              p.target_2,
                "has_broken_out":        p.has_broken_out,
                "breakout_date":         p.breakout_date,
                "breakout_pct":          p.breakout_pct,
            }
            for p in items
        ],
    }

