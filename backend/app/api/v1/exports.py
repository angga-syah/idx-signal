"""Excel export API endpoints."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services.exporter import export_signals, export_prices, export_movers

router = APIRouter(prefix="/exports", tags=["exports"])


@router.get("/signals")
def download_signals(
    signal_date: Optional[date] = None,
    min_score: float = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    if not signal_date:
        signal_date = date.today()

    output = export_signals(db, signal_date, min_score)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=buy_signals_{signal_date}.xlsx"},
    )


@router.get("/prices/{ticker}")
def download_prices(
    ticker: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    output = export_prices(db, ticker, start_date, end_date)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={ticker}_prices.xlsx"},
    )


@router.get("/movers")
def download_movers(
    target_date: Optional[date] = None,
    mover_type: str = Query("gainer", pattern="^(gainer|loser|active)$"),
    db: Session = Depends(get_db),
):
    if not target_date:
        target_date = date.today()

    output = export_movers(db, target_date, mover_type)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={mover_type}_{target_date}.xlsx"},
    )
