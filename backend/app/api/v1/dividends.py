"""Dividend prediction API endpoints."""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.dividend_predictor import get_dividend_predictions

router = APIRouter(prefix="/dividends", tags=["dividends"])


@router.get("/predictions")
def get_predictions(
    days_ahead: int = Query(default=180, ge=7, le=365),
    confidence: Optional[str] = Query(default=None, description="Filter: high, medium, low"),
    db: Session = Depends(get_db),
):
    """Return predicted upcoming dividend ex-dates based on historical patterns."""
    predictions = get_dividend_predictions(db, days_ahead=days_ahead, confidence_filter=confidence)
    in_window = sum(1 for p in predictions if p["in_buy_window"])
    high_conf = sum(1 for p in predictions if p["confidence"] == "high")
    return {
        "total": len(predictions),
        "in_buy_window": in_window,
        "high_confidence": high_conf,
        "predictions": predictions,
    }
