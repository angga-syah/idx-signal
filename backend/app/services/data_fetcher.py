"""Fetch stock data from yfinance with rate limiting and batch processing."""
import json
import time
import logging
import traceback
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd
import yfinance as yf
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import settings
from app.models.stock import Stock
from app.models.price import DailyPrice
from app.models.fundamental import FundamentalSnapshot

logger = logging.getLogger(__name__)


def fetch_batch_prices(
    db: Session,
    tickers: list[str],
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    period: str = "2y",
) -> dict[str, int]:
    """Fetch OHLCV data for a batch of tickers. Returns {ticker: rows_inserted}."""
    results = {}

    yf_tickers = [f"{t}.JK" for t in tickers]
    ticker_str = " ".join(yf_tickers)

    try:
        kwargs = {"threads": True, "progress": False, "group_by": "ticker"}
        if start_date and end_date:
            kwargs["start"] = start_date.isoformat()
            kwargs["end"] = (end_date + timedelta(days=1)).isoformat()
        else:
            kwargs["period"] = period

        data = yf.download(ticker_str, **kwargs)

        if data.empty:
            logger.warning(f"No data returned for batch: {tickers[:5]}...")
            return results

        for ticker in tickers:
            yf_ticker = f"{ticker}.JK"
            try:
                if len(yf_tickers) == 1:
                    ticker_data = data
                else:
                    if yf_ticker not in data.columns.get_level_values(0):
                        continue
                    ticker_data = data[yf_ticker].dropna(how="all")

                if ticker_data.empty:
                    continue

                stock = db.query(Stock).filter(Stock.ticker == ticker).first()
                if not stock:
                    continue

                existing_dates = set(
                    row[0] for row in db.query(DailyPrice.date)
                    .filter(DailyPrice.stock_id == stock.id)
                    .all()
                )

                rows_added = 0
                for idx, row in ticker_data.iterrows():
                    price_date = idx.date() if hasattr(idx, "date") else idx

                    if price_date in existing_dates:
                        continue

                    o, h, l, c = row.get("Open"), row.get("High"), row.get("Low"), row.get("Close")
                    v = row.get("Volume")

                    if pd.isna(c) or c == 0:
                        continue

                    db.add(DailyPrice(
                        stock_id=stock.id,
                        date=price_date,
                        open=float(o) if not pd.isna(o) else float(c),
                        high=float(h) if not pd.isna(h) else float(c),
                        low=float(l) if not pd.isna(l) else float(c),
                        close=float(c),
                        volume=int(v) if not pd.isna(v) else 0,
                    ))
                    rows_added += 1

                if rows_added > 0:
                    stock.last_price_date = price_date
                    results[ticker] = rows_added

            except Exception as e:
                logger.error(f"Error processing {ticker}: {e}")
                continue

        db.commit()

    except Exception as e:
        logger.error(f"Batch download failed: {e}")
        db.rollback()

    return results


def fetch_all_prices(db: Session, period: str = "2y", incremental: bool = True):
    """Fetch prices for all active stocks in batches."""
    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    batch_size = settings.YFINANCE_BATCH_SIZE
    total_inserted = 0
    errors = []

    logger.info(f"Fetching prices for {len(stocks)} stocks in batches of {batch_size}")

    total_batches = (len(stocks) + batch_size - 1) // batch_size

    for i in range(0, len(stocks), batch_size):
        batch_num = i // batch_size + 1
        batch = stocks[i:i + batch_size]
        batch_tickers = [s.ticker for s in batch]

        try:
            if incremental:
                min_date = None
                for stock in batch:
                    if stock.last_price_date:
                        d = stock.last_price_date
                        if min_date is None or d < min_date:
                            min_date = d

                if min_date:
                    start = min_date + timedelta(days=1)
                    end = date.today()
                    if start >= end:
                        logger.info(f"  Batch {batch_num}/{total_batches}: already up to date")
                        continue
                    result = fetch_batch_prices(db, batch_tickers, start_date=start, end_date=end)
                else:
                    result = fetch_batch_prices(db, batch_tickers, period=period)
            else:
                result = fetch_batch_prices(db, batch_tickers, period=period)

            batch_total = sum(result.values())
            total_inserted += batch_total
            logger.info(f"  Batch {batch_num}/{total_batches}: {batch_total} rows ({batch_tickers[0]}..{batch_tickers[-1]})")

        except BaseException as e:
            logger.error(f"  Batch {batch_num}/{total_batches} FAILED ({type(e).__name__}): {e}")
            logger.error(traceback.format_exc())
            errors.append(f"Batch {batch_num}: {e}")
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                logger.error("Process interrupted — saving progress and exiting")
                break
            continue

        if i + batch_size < len(stocks):
            time.sleep(settings.YFINANCE_DELAY_SECONDS)

    logger.info(f"Total rows inserted: {total_inserted}, errors: {len(errors)}")
    print(f"FINISHED: {total_inserted} rows, {len(errors)} errors", flush=True)
    return total_inserted, errors


_usd_idr_cache: dict = {}

def _get_usd_idr_rate() -> float:
    """Get USD/IDR exchange rate, cached for 1 hour."""
    import time as _time
    now = _time.time()
    if _usd_idr_cache.get("rate") and now - _usd_idr_cache.get("ts", 0) < 3600:
        return _usd_idr_cache["rate"]
    try:
        fx = yf.Ticker("USDIDR=X")
        rate = fx.fast_info.get("lastPrice") or fx.info.get("regularMarketPrice")
        if rate and 10000 < float(rate) < 30000:
            _usd_idr_cache["rate"] = float(rate)
            _usd_idr_cache["ts"] = now
            return float(rate)
    except Exception:
        pass
    return 16000.0  # reasonable fallback


def _fix_book_value_currency(book_value, pbv, current_price) -> tuple:
    """Detect and fix yfinance currency mismatch for IDX stocks.

    For some IDX stocks yfinance returns bookValue in USD while currentPrice
    is in IDR. This causes priceToBook to be IDR/USD (≈16000x too high).
    Heuristic: if pbv > 100 and book_value < 50, assume USD mismatch.
    """
    if book_value is None:
        return book_value, pbv
    if pbv is not None and pbv > 100 and book_value < 50 and current_price and current_price > 100:
        usd_idr = _get_usd_idr_rate()
        book_value_idr = book_value * usd_idr
        pbv_corrected = current_price / book_value_idr if book_value_idr > 0 else None
        logger.info(
            f"Currency fix applied: bookValue {book_value:.3f} USD → {book_value_idr:.0f} IDR, "
            f"PBV {pbv:.1f} → {pbv_corrected:.2f}"
        )
        return book_value_idr, pbv_corrected
    return book_value, pbv


def fetch_stock_fundamentals(db: Session, stock: Stock, target_date: Optional[date] = None, refresh: bool = False) -> Optional[FundamentalSnapshot]:
    """Fetch fundamental data for a single stock from yfinance."""
    if target_date is None:
        target_date = date.today()

    existing = db.query(FundamentalSnapshot).filter(
        FundamentalSnapshot.stock_id == stock.id,
        FundamentalSnapshot.date == target_date,
    ).first()
    if existing and not refresh:
        return existing

    try:
        t = yf.Ticker(stock.yf_ticker)
        info = t.info or {}

        current_price = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
        book_value = info.get("bookValue")
        pbv = info.get("priceToBook")

        # Fix currency mismatch (yfinance returns bookValue in USD for some IDX stocks)
        book_value, pbv = _fix_book_value_currency(book_value, pbv, current_price)

        # Sanity cap: PBV > 500 after currency fix is still bad data
        if pbv is not None and pbv > 500:
            pbv = None
        # Book value < 1 IDR for a stock priced > 100 IDR = clearly wrong (USD not converted)
        if book_value is not None and book_value > 0 and book_value < 1 and current_price and current_price > 100:
            book_value = None

        # PER: infinity (EPS=0) or astronomically high (>5000) → NULL (meaningless)
        # yfinance may return string "Infinity" or float('inf') for zero-EPS stocks
        import math as _math
        def _sanitize_pe(v):
            if v is None:
                return None
            try:
                v = float(v)
            except (TypeError, ValueError):
                return None
            return None if (_math.isinf(v) or _math.isnan(v) or v > 5000) else v
        per = _sanitize_pe(info.get("trailingPE"))
        forward_pe = _sanitize_pe(info.get("forwardPE"))

        # ROE: > 1000% or < -1000% almost always a book-value data error (tiny equity in wrong currency)
        roe_raw = info.get("returnOnEquity")
        roe = None if (roe_raw is not None and abs(roe_raw) > 10) else roe_raw

        # Compute dividend yield from dividendRate / price (most reliable for IDX stocks).
        # yfinance's dividendYield field is inconsistent: high-yield stocks return percentage
        # (e.g., 13.1 for 13.1%) but low-yield stocks (<1%) return fraction (e.g., 0.26 for 0.26%),
        # causing the >1.0 normalization threshold to miss low-yield cases like TKIM.
        div_rate = info.get("dividendRate")
        price_for_yield = info.get("regularMarketPrice") or info.get("previousClose") or current_price
        if div_rate and price_for_yield and price_for_yield > 0:
            div_yield = div_rate / price_for_yield
        else:
            div_yield = info.get("dividendYield")
            if div_yield is not None and div_yield > 1.0:
                div_yield = div_yield / 100

        if existing and refresh:
            existing.market_cap = info.get("marketCap")
            existing.pbv = pbv
            existing.per = per
            existing.forward_pe = forward_pe
            existing.eps = info.get("trailingEps")
            existing.book_value = book_value
            existing.dividend_yield = div_yield
            existing.roe = roe
            existing.roa = info.get("returnOnAssets")
            existing.debt_to_equity = info.get("debtToEquity")
            existing.profit_margin = info.get("profitMargins")
            existing.operating_margin = info.get("operatingMargins")
            existing.revenue_growth = info.get("revenueGrowth")
            existing.earnings_growth = info.get("earningsGrowth")
            existing.beta = info.get("beta")
            piotroski, details = _calculate_piotroski(t)
            existing.piotroski_score = piotroski
            existing.piotroski_details = json.dumps(details)
            db.commit()
            return existing

        snapshot = FundamentalSnapshot(
            stock_id=stock.id,
            date=target_date,
            market_cap=info.get("marketCap"),
            pbv=pbv,
            per=per,
            forward_pe=forward_pe,
            eps=info.get("trailingEps"),
            book_value=book_value,
            dividend_yield=div_yield,
            roe=roe,
            roa=info.get("returnOnAssets"),
            debt_to_equity=info.get("debtToEquity"),
            profit_margin=info.get("profitMargins"),
            operating_margin=info.get("operatingMargins"),
            revenue_growth=info.get("revenueGrowth"),
            earnings_growth=info.get("earningsGrowth"),
            beta=info.get("beta"),
        )

        piotroski, details = _calculate_piotroski(t)
        snapshot.piotroski_score = piotroski
        snapshot.piotroski_details = json.dumps(details)

        db.add(snapshot)
        db.commit()
        return snapshot

    except Exception as e:
        logger.error(f"Error fetching fundamentals for {stock.ticker}: {e}")
        db.rollback()
        return None


def fetch_all_fundamentals(db: Session):
    """Fetch fundamentals for all active stocks (rate limited)."""
    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    today = date.today()
    total = 0
    errors = []

    logger.info(f"Fetching fundamentals for {len(stocks)} stocks")

    for i, stock in enumerate(stocks):
        result = fetch_stock_fundamentals(db, stock, today)
        if result:
            total += 1
        else:
            errors.append(stock.ticker)

        if (i + 1) % 50 == 0:
            logger.info(f"  Progress: {i + 1}/{len(stocks)}")

        time.sleep(1.0)

    logger.info(f"Fundamentals fetched: {total}/{len(stocks)}")
    return total, errors


def _calculate_piotroski(ticker_obj) -> tuple[int | None, dict]:
    """Calculate Piotroski F-Score from yfinance financial statements."""
    score = 0
    details = {}

    try:
        financials = ticker_obj.financials
        balance = ticker_obj.balance_sheet
        cashflow = ticker_obj.cashflow

        if financials is None or financials.empty or balance is None or balance.empty:
            return None, {"error": "no financial data"}

        def safe_get(df, key, col=0):
            if key in df.index and col < len(df.columns):
                val = df.loc[key].iloc[col]
                return float(val) if pd.notna(val) else 0.0
            return 0.0

        # 1. Positive Net Income
        ni = safe_get(financials, "Net Income", 0)
        details["net_income_positive"] = ni > 0
        score += 1 if ni > 0 else 0

        # 2. Positive Operating Cash Flow
        ocf = 0.0
        if cashflow is not None and not cashflow.empty:
            for key in ["Operating Cash Flow", "Total Cash From Operating Activities"]:
                ocf = safe_get(cashflow, key, 0)
                if ocf != 0:
                    break
        details["ocf_positive"] = ocf > 0
        score += 1 if ocf > 0 else 0

        # 3. ROA increasing
        ta_cur = safe_get(balance, "Total Assets", 0)
        ta_pri = safe_get(balance, "Total Assets", 1)
        ni_pri = safe_get(financials, "Net Income", 1)
        roa_cur = ni / ta_cur if ta_cur else 0
        roa_pri = ni_pri / ta_pri if ta_pri else 0
        details["roa_increasing"] = roa_cur > roa_pri
        score += 1 if roa_cur > roa_pri else 0

        # 4. OCF > Net Income (earnings quality)
        details["ocf_gt_ni"] = ocf > ni
        score += 1 if ocf > ni else 0

        # 5. Leverage decreasing
        td_cur = safe_get(balance, "Total Debt", 0) or safe_get(balance, "Long Term Debt", 0)
        td_pri = safe_get(balance, "Total Debt", 1) or safe_get(balance, "Long Term Debt", 1)
        lev_cur = td_cur / ta_cur if ta_cur else 0
        lev_pri = td_pri / ta_pri if ta_pri else 0
        details["leverage_decreasing"] = lev_cur < lev_pri
        score += 1 if lev_cur < lev_pri else 0

        # 6. Current ratio increasing
        ca_cur = safe_get(balance, "Current Assets", 0)
        cl_cur = safe_get(balance, "Current Liabilities", 0)
        ca_pri = safe_get(balance, "Current Assets", 1)
        cl_pri = safe_get(balance, "Current Liabilities", 1)
        cr_cur = ca_cur / cl_cur if cl_cur else 0
        cr_pri = ca_pri / cl_pri if cl_pri else 0
        details["current_ratio_increasing"] = cr_cur > cr_pri
        score += 1 if cr_cur > cr_pri else 0

        # 7. No dilution
        shares_cur = safe_get(balance, "Share Issued", 0) or safe_get(balance, "Ordinary Shares Number", 0)
        shares_pri = safe_get(balance, "Share Issued", 1) or safe_get(balance, "Ordinary Shares Number", 1)
        no_dilution = shares_cur <= shares_pri if shares_pri > 0 else True
        details["no_dilution"] = no_dilution
        score += 1 if no_dilution else 0

        # 8. Gross margin increasing
        gp_cur = safe_get(financials, "Gross Profit", 0)
        rev_cur = safe_get(financials, "Total Revenue", 0)
        gp_pri = safe_get(financials, "Gross Profit", 1)
        rev_pri = safe_get(financials, "Total Revenue", 1)
        gm_cur = gp_cur / rev_cur if rev_cur else 0
        gm_pri = gp_pri / rev_pri if rev_pri else 0
        details["gross_margin_increasing"] = gm_cur > gm_pri
        score += 1 if gm_cur > gm_pri else 0

        # 9. Asset turnover increasing
        at_cur = rev_cur / ta_cur if ta_cur else 0
        at_pri = rev_pri / ta_pri if ta_pri else 0
        details["asset_turnover_increasing"] = at_cur > at_pri
        score += 1 if at_cur > at_pri else 0

    except Exception as e:
        details["error"] = str(e)

    return score, details
