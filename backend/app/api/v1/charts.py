"""Chart data API endpoints."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.stock import Stock
from app.models.price import DailyPrice
from app.models.signal import BuySignal
from app.services.technical import calculate_all_indicators
from app.services.signal_engine import load_prices_as_df
from app.services.intraday_fetcher import get_intraday_ohlcv

router = APIRouter(prefix="/charts", tags=["charts"])

PERIOD_MAP = {
    "1m": 30,
    "3m": 90,
    "6m": 180,
    "1y": 365,
    "2y": 730,
    "5y": 1825,
    "max": 9999,
}


@router.get("/{ticker}/ohlcv")
def get_chart_ohlcv(
    ticker: str,
    period: str = Query("1y", pattern="^(1m|3m|6m|1y|2y|5y|max)$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    query = db.query(DailyPrice).filter(DailyPrice.stock_id == stock.id)

    if start_date and end_date:
        query = query.filter(DailyPrice.date >= start_date, DailyPrice.date <= end_date)
    else:
        days = PERIOD_MAP.get(period, 365)
        cutoff = date.today() - timedelta(days=days)
        query = query.filter(DailyPrice.date >= cutoff)

    prices = query.order_by(DailyPrice.date.asc()).all()

    return [{
        "time": p.date.isoformat(),
        "open": p.open,
        "high": p.high,
        "low": p.low,
        "close": p.close,
        "volume": p.volume,
    } for p in prices]


@router.get("/{ticker}/indicators")
def get_chart_indicators(
    ticker: str,
    period: str = Query("1y", pattern="^(1m|3m|6m|1y|2y|5y|max)$"),
    indicators: str = Query("ema_20,rsi_14,macd"),
    db: Session = Depends(get_db),
):
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    df = load_prices_as_df(db, stock.id, limit=2000)
    if df.empty:
        return {}

    df = calculate_all_indicators(df)

    days = PERIOD_MAP.get(period, 365)
    cutoff = date.today() - timedelta(days=days)
    df = df[df.index >= cutoff]

    requested = [i.strip() for i in indicators.split(",")]
    result = {}

    for ind_name in requested:
        if ind_name in df.columns:
            series = df[ind_name].dropna()
            result[ind_name] = [
                {"time": idx.isoformat(), "value": round(float(val), 4)}
                for idx, val in series.items()
            ]

    # Always include MACD as a group
    if "macd" in requested:
        for col in ["macd", "macd_signal", "macd_histogram"]:
            if col in df.columns and col not in result:
                series = df[col].dropna()
                result[col] = [
                    {"time": idx.isoformat(), "value": round(float(val), 4)}
                    for idx, val in series.items()
                ]

    # Bollinger bands as group
    if "bb_upper" in requested or "bollinger" in indicators:
        for col in ["bb_upper", "bb_middle", "bb_lower"]:
            if col in df.columns and col not in result:
                series = df[col].dropna()
                result[col] = [
                    {"time": idx.isoformat(), "value": round(float(val), 4)}
                    for idx, val in series.items()
                ]

    return result


@router.get("/{ticker}/signals")
def get_chart_signals(
    ticker: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    query = db.query(BuySignal).filter(BuySignal.stock_id == stock.id)
    if start_date:
        query = query.filter(BuySignal.signal_date >= start_date)
    if end_date:
        query = query.filter(BuySignal.signal_date <= end_date)

    signals = query.order_by(BuySignal.signal_date.asc()).all()

    return [{
        "time": s.signal_date.isoformat(),
        "position": "belowBar",
        "color": "#22c55e" if s.confidence == "strong" else "#eab308" if s.confidence == "moderate" else "#94a3b8",
        "shape": "arrowUp",
        "text": f"Score: {s.total_score:.0f}",
        "score": s.total_score,
        "confidence": s.confidence,
        "entry": s.entry_price,
        "target": s.target_1,
        "stop_loss": s.stop_loss,
    } for s in signals]


@router.get("/{ticker}/intraday")
def get_chart_intraday(
    ticker: str,
    days: int = Query(default=5, ge=1, le=60, description="Jumlah hari terakhir (max 60)"),
    db: Session = Depends(get_db),
):
    """5-minute OHLCV data untuk intraday chart.

    Returns list of {time (unix ts seconds UTC), open, high, low, close, volume}.
    Compatible with lightweight-charts v4 intraday mode.
    """
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    data = get_intraday_ohlcv(db, stock.id, days=days)
    return data
