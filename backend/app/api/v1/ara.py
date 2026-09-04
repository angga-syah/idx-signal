"""ARA (Auto Reject Atas) candidate API endpoints."""
import json
from datetime import date, timedelta
from typing import Optional
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services.ara_detector import scan_ara_candidates, generate_ara_analysis

router = APIRouter(prefix="/ara", tags=["ara"])

_ARA_CACHE_FILE = Path("/app/data/ara_cache.json")


def _load_cache() -> Optional[dict]:
    try:
        if _ARA_CACHE_FILE.exists():
            data = json.loads(_ARA_CACHE_FILE.read_text())
            return data
    except Exception:
        pass
    return None


def _save_cache(data: dict):
    try:
        _ARA_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _ARA_CACHE_FILE.write_text(json.dumps(data, default=str))
    except Exception:
        pass


@router.get("")
def get_ara_candidates(
    scan_date: Optional[date] = None,
    threshold: int = Query(50, ge=30, le=90),
    limit: int = Query(30, ge=5, le=100),
    confidence: Optional[str] = Query(None, pattern="^(high|medium|watch)$"),
    force_refresh: bool = False,
    db: Session = Depends(get_db),
):
    """Return ARA candidate stocks for a given date.

    Uses cached result if scan_date matches today and force_refresh=false.
    """
    target = scan_date or date.today()

    # Try cache first (for today's scan)
    if not force_refresh and scan_date is None:
        cached = _load_cache()
        if cached and cached.get("scan_date") == target.isoformat():
            candidates = cached.get("candidates", [])
            if confidence:
                candidates = [c for c in candidates if c["confidence"] == confidence]
            return {
                "scan_date":   target.isoformat(),
                "total":       len(candidates),
                "candidates":  candidates[:limit],
                "ai_analysis": cached.get("ai_analysis"),
                "cached":      True,
            }

    # Run scan
    candidates = scan_ara_candidates(db, scan_date=target, threshold=threshold)

    # Generate AI analysis
    ai_analysis = generate_ara_analysis(candidates)

    # Cache result
    _save_cache({
        "scan_date":   target.isoformat(),
        "candidates":  candidates,
        "ai_analysis": ai_analysis,
    })

    if confidence:
        candidates = [c for c in candidates if c["confidence"] == confidence]

    return {
        "scan_date":   target.isoformat(),
        "total":       len(candidates),
        "candidates":  candidates[:limit],
        "ai_analysis": ai_analysis,
        "cached":      False,
    }


@router.get("/latest")
def get_latest_ara(db: Session = Depends(get_db)):
    """Return the latest cached ARA scan (no re-scan)."""
    cached = _load_cache()
    if cached:
        return {
            "scan_date":   cached.get("scan_date"),
            "total":       len(cached.get("candidates", [])),
            "candidates":  cached.get("candidates", [])[:20],
            "ai_analysis": cached.get("ai_analysis"),
        }
    return {"scan_date": None, "total": 0, "candidates": [], "ai_analysis": None}


@router.get("/history")
def get_ara_history(
    days: int = Query(30, ge=1, le=180),
    confidence: Optional[str] = Query(None, pattern="^(high|medium|watch)$"),
    db: Session = Depends(get_db),
):
    """Daily summary of ARA scans — total signals per date, breakdown by confidence.

    Returns list sorted newest-first. Use ?confidence=high to filter.
    Mirrors the pattern of /signals/history and /accumulation/history.
    """
    from sqlalchemy import text as _text
    rows = db.execute(_text("""
        SELECT
            scan_date,
            COUNT(*) FILTER (WHERE confidence = 'high')   AS high_count,
            COUNT(*) FILTER (WHERE confidence = 'medium') AS medium_count,
            COUNT(*) FILTER (WHERE confidence = 'watch')  AS watch_count,
            COUNT(*) AS total
        FROM ara_signals
        WHERE scan_date >= CURRENT_DATE - :days * INTERVAL '1 day'
        GROUP BY scan_date
        ORDER BY scan_date DESC
    """), {"days": days}).fetchall()

    return {
        "days":    days,
        "history": [
            {
                "scan_date":    str(r[0]),
                "high":         r[1],
                "medium":       r[2],
                "watch":        r[3],
                "total":        r[4],
            }
            for r in rows
        ],
    }


@router.get("/date/{scan_date}")
def get_ara_by_date(
    scan_date: date,
    confidence: Optional[str] = Query(None, pattern="^(high|medium|watch)$"),
    db: Session = Depends(get_db),
):
    """Return all ARA signals stored for a specific scan_date (from DB, no re-scan)."""
    from app.services.ara_detector import get_ara_signals_from_db
    candidates = get_ara_signals_from_db(db, scan_date)
    if confidence:
        candidates = [c for c in candidates if c.get("confidence") == confidence]
    return {
        "scan_date":  scan_date.isoformat(),
        "total":      len(candidates),
        "candidates": candidates,
    }


@router.get("/performance")
def get_ara_performance(
    days: int = Query(60, ge=7, le=180),
    confidence: Optional[str] = Query(None, pattern="^(high|medium|watch)$"),
    db: Session = Depends(get_db),
):
    """Accuracy of stored ARA predictions vs actual ARA hits the next trading day.

    For each scan_date that has stored ara_signals, finds the next trading day
    and checks which stocks actually hit ARA — then computes TP/FP/precision/recall.
    """
    from sqlalchemy import text as _text

    rows = db.execute(_text("""
        WITH next_days AS (
            SELECT a.scan_date,
                   MIN(dp.date) AS next_date
            FROM ara_signals a
            JOIN daily_prices dp ON dp.date > a.scan_date
            WHERE a.scan_date >= CURRENT_DATE - :days * INTERVAL '1 day'
            GROUP BY a.scan_date
        ),
        actual_ara AS (
            SELECT nd.scan_date, s.ticker
            FROM next_days nd
            JOIN daily_prices t ON t.date = nd.next_date
            JOIN stocks s ON s.id = t.stock_id
            JOIN daily_prices p ON p.stock_id = t.stock_id AND p.date = nd.scan_date
            WHERE p.close > 0
              AND (t.close - p.close) / p.close >= CASE
                WHEN p.close < 200  THEN 0.35 * 0.95
                WHEN p.close < 5000 THEN 0.25 * 0.95
                ELSE 0.20 * 0.95
              END
        ),
        pred AS (
            SELECT a.scan_date, a.ticker, a.confidence
            FROM ara_signals a
            WHERE a.scan_date >= CURRENT_DATE - :days * INTERVAL '1 day'
              AND (:conf = '' OR a.confidence = :conf)
        )
        SELECT
            p.scan_date,
            nd.next_date,
            COUNT(DISTINCT p.ticker)                                              AS total_pred,
            COUNT(DISTINCT aa.ticker)                                             AS total_actual,
            COUNT(DISTINCT CASE WHEN aa.ticker IS NOT NULL THEN p.ticker END)     AS tp
        FROM pred p
        LEFT JOIN actual_ara aa ON aa.scan_date = p.scan_date AND aa.ticker = p.ticker
        JOIN next_days nd ON nd.scan_date = p.scan_date
        GROUP BY p.scan_date, nd.next_date
        ORDER BY p.scan_date DESC
    """), {"days": days, "conf": confidence or ""}).fetchall()

    result = []
    total_tp = total_pred = total_actual = 0
    for r in rows:
        scan_date_r, next_date_r, n_pred, n_actual, tp = r
        fp = n_pred - tp
        fn = n_actual - tp
        precision = round(tp / n_pred * 100, 1) if n_pred > 0 else 0.0
        recall    = round(tp / n_actual * 100, 1) if n_actual > 0 else 0.0
        total_tp     += tp
        total_pred   += n_pred
        total_actual += n_actual
        result.append({
            "scan_date":        str(scan_date_r),
            "next_date":        str(next_date_r) if next_date_r else None,
            "total_signals":    n_pred,
            "total_ara_actual": n_actual,
            "tp":               tp,
            "fp":               fp,
            "fn":               fn,
            "precision":        precision,
            "recall":           recall,
        })

    overall_precision = round(total_tp / total_pred * 100, 1) if total_pred > 0 else 0.0
    overall_recall    = round(total_tp / total_actual * 100, 1) if total_actual > 0 else 0.0

    return {
        "days":               days,
        "overall_precision":  overall_precision,
        "overall_recall":     overall_recall,
        "total_signals":      total_pred,
        "total_tp":           total_tp,
        "total_ara_actual":   total_actual,
        "by_day":             result,
    }
