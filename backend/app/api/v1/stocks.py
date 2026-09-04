"""Stock and sector API endpoints."""
import logging
from datetime import date
from typing import Optional
import math

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_db
from app.models.stock import Stock, Sector
from app.models.price import DailyPrice
from app.models.fundamental import FundamentalSnapshot
from app.models.foreign_flow import ForeignFlow
from app.schemas.stock import (
    StockResponse, StockListResponse, SectorResponse,
    PriceResponse, FundamentalResponse, StockCreate,
)

router = APIRouter(prefix="/stocks", tags=["stocks"])
sector_router = APIRouter(prefix="/sectors", tags=["sectors"])


@sector_router.get("", response_model=list[SectorResponse])
def list_sectors(db: Session = Depends(get_db)):
    return db.query(Sector).order_by(Sector.name).all()


@router.get("", response_model=StockListResponse)
def list_stocks(
    sector_id: Optional[int] = None,
    board: Optional[str] = None,
    search: Optional[str] = None,
    is_active: bool = True,
    sort_by: str = Query("ticker", pattern="^(ticker|name|shares_outstanding|sector_name|board|last_price_date|market_cap)$"),
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(Stock).options(joinedload(Stock.sector))

    if is_active:
        query = query.filter(Stock.is_active == True)
    if sector_id:
        query = query.filter(Stock.sector_id == sector_id)
    if board:
        query = query.filter(Stock.board == board)
    if search:
        search_term = f"%{search}%"
        query = query.filter(
            (Stock.ticker.ilike(search_term)) | (Stock.name.ilike(search_term))
        )

    total = query.count()
    pages = math.ceil(total / per_page) if total > 0 else 1

    # Subquery for last close price per stock
    from sqlalchemy import func as sa_func
    latest_date_sq = (
        db.query(DailyPrice.stock_id, sa_func.max(DailyPrice.date).label("max_date"))
        .group_by(DailyPrice.stock_id)
        .subquery()
    )
    latest_price_sq = (
        db.query(DailyPrice.stock_id, DailyPrice.close.label("last_close"))
        .join(latest_date_sq, (DailyPrice.stock_id == latest_date_sq.c.stock_id) & (DailyPrice.date == latest_date_sq.c.max_date))
        .subquery()
    )

    # Join last close for market_cap sort and display
    query = query.outerjoin(latest_price_sq, Stock.id == latest_price_sq.c.stock_id)
    query = query.add_columns(latest_price_sq.c.last_close)

    if sort_by == "market_cap":
        sort_col = (Stock.shares_outstanding * latest_price_sq.c.last_close)
    elif sort_by == "sector_name":
        query = query.join(Sector, Stock.sector_id == Sector.id)
        sort_col = Sector.name
    else:
        sort_map = {
            "ticker": Stock.ticker,
            "name": Stock.name,
            "shares_outstanding": Stock.shares_outstanding,
            "board": Stock.board,
            "last_price_date": Stock.last_price_date,
        }
        sort_col = sort_map.get(sort_by, Stock.ticker)
    order = sort_col.desc() if sort_dir == "desc" else sort_col.asc()
    rows = query.order_by(order).offset((page - 1) * per_page).limit(per_page).all()

    result_items = []
    for row in rows:
        stock = row[0] if isinstance(row, tuple) else row.Stock if hasattr(row, 'Stock') else row
        last_close = row[-1] if isinstance(row, tuple) else getattr(row, 'last_close', None)
        resp = StockResponse.model_validate(stock)
        resp.sector_name = stock.sector.name
        resp.last_close = last_close
        result_items.append(resp)

    return StockListResponse(items=result_items, total=total, page=page, per_page=per_page, pages=pages)


@router.post("", response_model=StockResponse, status_code=201)
def create_stock(body: StockCreate, db: Session = Depends(get_db)):
    """Add a new stock and fetch its 1-year price history."""
    # Check duplicate
    existing = db.query(Stock).filter(Stock.ticker == body.ticker).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Stock {body.ticker} already exists")

    # Validate sector
    sector = db.query(Sector).filter(Sector.id == body.sector_id).first()
    if not sector:
        raise HTTPException(status_code=400, detail=f"Sector {body.sector_id} not found")

    # Create stock
    stock = Stock(
        ticker=body.ticker,
        yf_ticker=f"{body.ticker}.JK",
        name=body.name,
        sector_id=body.sector_id,
        board=body.board,
        shares_outstanding=body.shares_outstanding,
        is_active=True,
    )
    db.add(stock)
    db.commit()
    db.refresh(stock)

    # Fetch 1yr prices in background (non-blocking)
    try:
        from app.services.data_fetcher import fetch_batch_prices
        fetch_batch_prices(db, [body.ticker], period="1y")
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Price fetch for {body.ticker} failed: {e}")

    db.refresh(stock)
    resp = StockResponse.model_validate(stock)
    resp.sector_name = sector.name
    return resp


@router.get("/{ticker}", response_model=StockResponse)
def get_stock(ticker: str, db: Session = Depends(get_db)):
    stock = db.query(Stock).options(joinedload(Stock.sector)).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")
    resp = StockResponse.model_validate(stock)
    resp.sector_name = stock.sector.name
    return resp


@router.get("/{ticker}/prices", response_model=list[PriceResponse])
def get_stock_prices(
    ticker: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
):
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    query = db.query(DailyPrice).filter(DailyPrice.stock_id == stock.id)
    if start_date:
        query = query.filter(DailyPrice.date >= start_date)
    if end_date:
        query = query.filter(DailyPrice.date <= end_date)

    prices = query.order_by(DailyPrice.date.desc()).limit(limit).all()
    return prices


@router.get("/{ticker}/fundamentals", response_model=list[FundamentalResponse])
def get_stock_fundamentals(
    ticker: str,
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    snapshots = (
        db.query(FundamentalSnapshot)
        .filter(FundamentalSnapshot.stock_id == stock.id)
        .order_by(FundamentalSnapshot.date.desc())
        .limit(limit)
        .all()
    )
    return snapshots


# In-memory cache: {yf_ticker: {"data": {...}, "ts": float}}
_corp_action_cache: dict = {}

@router.get("/{ticker}/corporate-actions")
def get_corporate_actions(ticker: str, db: Session = Depends(get_db)):
    """Dividends, splits, and upcoming calendar from yfinance."""
    import time, yfinance as yf

    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    yf_ticker = stock.yf_ticker
    cached = _corp_action_cache.get(yf_ticker)
    if cached and time.time() - cached["ts"] < 86400:  # cache 24h
        return cached["data"]

    try:
        t = yf.Ticker(yf_ticker)

        # Dividends
        dividends = []
        try:
            divs = t.dividends
            if divs is not None and len(divs) > 0:
                for dt, amount in divs.items():
                    dividends.append({
                        "date": str(dt.date()),
                        "amount": round(float(amount), 4),
                        "type": "dividend",
                    })
                dividends = list(reversed(dividends))  # newest first
        except Exception:
            pass

        # Splits
        splits = []
        try:
            spls = t.splits
            if spls is not None and len(spls) > 0:
                for dt, ratio in spls.items():
                    splits.append({
                        "date": str(dt.date()),
                        "ratio": float(ratio),
                        "label": f"{int(ratio)}:1",
                        "type": "split",
                    })
                splits = list(reversed(splits))
        except Exception:
            pass

        # Calendar (next earnings, ex-div)
        calendar = {}
        try:
            cal = t.calendar
            if cal:
                if "Earnings Date" in cal:
                    ed = cal["Earnings Date"]
                    calendar["next_earnings"] = str(ed[0].date()) if hasattr(ed[0], "date") else str(ed[0]) if ed else None
                if "Ex-Dividend Date" in cal:
                    xd = cal["Ex-Dividend Date"]
                    calendar["ex_dividend_date"] = str(xd) if xd else None
                if "EPS Estimate" in cal:
                    calendar["eps_estimate"] = cal.get("EPS Estimate")
                if "Revenue Estimate" in cal:
                    calendar["revenue_estimate"] = cal.get("Revenue Estimate")
        except Exception:
            pass

        # IDX CA data — read from DB (fast, stored nightly)
        idx_events = []
        idx_available = False
        try:
            from app.services.idx_ca_fetcher import get_idx_corporate_actions
            idx_events = get_idx_corporate_actions(ticker.upper(), db=db)
            idx_available = True
        except Exception as idx_e:
            logger.warning(f"IDX CA DB read failed for {ticker}: {idx_e}")

        result = {
            "ticker": ticker.upper(),
            "dividends": dividends[:50],
            "splits": splits,
            "calendar": calendar,
            "idx_events": idx_events[:100],
            "idx_available": idx_available,
        }
        _corp_action_cache[yf_ticker] = {"data": result, "ts": time.time()}
        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{ticker}/foreign-flow")
def get_foreign_flow(
    ticker: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = Query(120, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """Net foreign buy/sell history for a stock (from IDX daily data)."""
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {ticker} not found")

    query = (
        db.query(ForeignFlow, DailyPrice.close)
        .outerjoin(DailyPrice, (DailyPrice.stock_id == ForeignFlow.stock_id) & (DailyPrice.date == ForeignFlow.date))
        .filter(ForeignFlow.stock_id == stock.id)
    )
    if start_date:
        query = query.filter(ForeignFlow.date >= start_date)
    if end_date:
        query = query.filter(ForeignFlow.date <= end_date)

    rows = query.order_by(ForeignFlow.date.desc()).limit(limit).all()
    return [
        {
            "date": r.ForeignFlow.date.isoformat(),
            "foreign_buy": r.ForeignFlow.foreign_buy,
            "foreign_sell": r.ForeignFlow.foreign_sell,
            "net_foreign": r.ForeignFlow.net_foreign,
            "volume": r.ForeignFlow.volume,
            "close_price": r.close,
        }
        for r in reversed(rows)  # oldest first for charting
    ]
