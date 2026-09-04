"""Excel export functionality using openpyxl."""
import io
from datetime import date
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from sqlalchemy.orm import Session

from app.models.signal import BuySignal
from app.models.stock import Stock
from app.models.price import DailyPrice


HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
HEADER_FILL = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
HEADER_ALIGN = Alignment(horizontal="center", vertical="center")
THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def _style_header(ws, col_count: int):
    for col in range(1, col_count + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGN
        cell.border = THIN_BORDER


def _format_market_cap(mc: int | None) -> str:
    if not mc:
        return "N/A"
    if mc >= 1e12:
        return f"{mc / 1e12:.1f}T"
    if mc >= 1e9:
        return f"{mc / 1e9:.0f}B"
    return f"{mc / 1e6:.0f}M"


def export_signals(db: Session, signal_date: date, min_score: float = 0) -> io.BytesIO:
    """Export buy signals to Excel."""
    signals = (
        db.query(BuySignal)
        .join(Stock)
        .filter(
            BuySignal.signal_date == signal_date,
            BuySignal.total_score >= min_score,
        )
        .order_by(BuySignal.total_score.desc())
        .all()
    )

    wb = Workbook()
    ws = wb.active
    ws.title = f"Signals {signal_date}"

    headers = [
        "Rank", "Ticker", "Name", "Sector", "Score", "Technical", "Fundamental",
        "Confidence", "Risk", "Market Cap", "Market Cap Cat",
        "Open", "Close", "Volume", "Avg Vol 20D",
        "Entry", "Stop Loss", "Target 1", "Target 2", "R:R",
    ]
    ws.append(headers)
    _style_header(ws, len(headers))

    for i, sig in enumerate(signals, 1):
        ws.append([
            i,
            sig.stock.ticker,
            sig.stock.name,
            sig.stock.sector.name,
            sig.total_score,
            sig.technical_score,
            sig.fundamental_score,
            sig.confidence,
            sig.risk_level,
            _format_market_cap(sig.market_cap),
            sig.market_cap_category,
            sig.open_price,
            sig.close_price,
            sig.volume_on_date,
            sig.avg_volume_20d,
            sig.entry_price,
            sig.stop_loss,
            sig.target_1,
            sig.target_2,
            sig.risk_reward_ratio,
        ])

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 25)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def export_prices(db: Session, ticker: str, start_date: Optional[date] = None, end_date: Optional[date] = None) -> io.BytesIO:
    """Export stock price history to Excel."""
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        raise ValueError(f"Stock {ticker} not found")

    query = db.query(DailyPrice).filter(DailyPrice.stock_id == stock.id)
    if start_date:
        query = query.filter(DailyPrice.date >= start_date)
    if end_date:
        query = query.filter(DailyPrice.date <= end_date)
    prices = query.order_by(DailyPrice.date.desc()).all()

    wb = Workbook()
    ws = wb.active
    ws.title = f"{ticker} Prices"

    headers = ["Date", "Open", "High", "Low", "Close", "Volume"]
    ws.append(headers)
    _style_header(ws, len(headers))

    for p in prices:
        ws.append([p.date.isoformat(), p.open, p.high, p.low, p.close, p.volume])

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 20)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def export_movers(db: Session, target_date: date, mover_type: str = "gainer") -> io.BytesIO:
    """Export top gainers/losers/active to Excel."""
    from sqlalchemy import case

    subq = (
        db.query(
            DailyPrice.stock_id,
            DailyPrice.open,
            DailyPrice.close,
            DailyPrice.high,
            DailyPrice.low,
            DailyPrice.volume,
            ((DailyPrice.close - DailyPrice.open) / DailyPrice.open * 100).label("change_pct"),
        )
        .filter(DailyPrice.date == target_date)
        .subquery()
    )

    from sqlalchemy.orm import aliased
    results = (
        db.query(Stock, subq)
        .join(subq, Stock.id == subq.c.stock_id)
        .all()
    )

    if mover_type == "gainer":
        results.sort(key=lambda r: r.change_pct or 0, reverse=True)
    elif mover_type == "loser":
        results.sort(key=lambda r: r.change_pct or 0)
    else:  # active
        results.sort(key=lambda r: r.volume or 0, reverse=True)

    wb = Workbook()
    ws = wb.active
    ws.title = f"{mover_type.title()} {target_date}"

    headers = ["Rank", "Ticker", "Name", "Sector", "Open", "Close", "High", "Low", "Change %", "Volume"]
    ws.append(headers)
    _style_header(ws, len(headers))

    for i, r in enumerate(results[:50], 1):
        stock = r[0]
        ws.append([
            i, stock.ticker, stock.name, stock.sector.name,
            r.open, r.close, r.high, r.low,
            round(r.change_pct, 2) if r.change_pct else 0,
            r.volume,
        ])

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 25)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output
