"""AI daily analysis API endpoints."""
import json
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.ai_recommendation import AiDailyAnalysis

router = APIRouter(prefix="/ai-analysis", tags=["ai-analysis"])


def _serialize(rec: AiDailyAnalysis) -> dict:
    return {
        "id":               rec.id,
        "date":             str(rec.date),
        "generated_at":     rec.generated_at.isoformat() if rec.generated_at else None,
        "model_used":       rec.model_used,
        "candidates_count": rec.candidates_count,
        "prepump_count":    rec.prepump_count,
        "ara_count":        rec.ara_count,
        "acc_count":        rec.acc_count,
        "market_view":      rec.market_view,
        "top_picks":        json.loads(rec.top_picks)  if rec.top_picks  else [],
        "watch_list":       json.loads(rec.watch_list) if rec.watch_list else [],
        "avoid_list":       json.loads(rec.avoid_list) if rec.avoid_list else [],
        "key_risks":        rec.key_risks,
        "confidence":       rec.confidence,
        "tokens_input":     rec.tokens_input,
        "tokens_output":    rec.tokens_output,
        "cost_usd":         rec.cost_usd,
        "error":            rec.error,
    }


@router.get("/latest")
def get_latest(db: Session = Depends(get_db)):
    rec = (
        db.query(AiDailyAnalysis)
        .filter(AiDailyAnalysis.top_picks.isnot(None))
        .order_by(AiDailyAnalysis.date.desc())
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="No AI analysis found")
    return _serialize(rec)


@router.get("/date/{target_date}")
def get_by_date(target_date: date, db: Session = Depends(get_db)):
    rec = db.query(AiDailyAnalysis).filter(AiDailyAnalysis.date == target_date).first()
    if not rec:
        raise HTTPException(status_code=404, detail=f"No analysis for {target_date}")
    return _serialize(rec)


@router.get("/history")
def get_history(
    limit: int = Query(10, ge=1, le=60),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AiDailyAnalysis)
        .order_by(AiDailyAnalysis.date.desc())
        .limit(limit)
        .all()
    )
    return [_serialize(r) for r in rows]
