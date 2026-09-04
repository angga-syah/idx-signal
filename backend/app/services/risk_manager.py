"""Risk management — position sizing and portfolio-level guardrails.

Position sizing formula:
  risk_amount  = portfolio_value * risk_pct_per_trade
  position_idr = risk_amount / (entry - stop_loss) * entry
  lots         = floor(position_idr / entry / 100)   # IDX: 1 lot = 100 shares

Portfolio guardrails:
  - Recent SL hit rate > 50% (last 10 filled signals) → reduce to half position
  - Recent SL hit rate > 70% → warning only (IHSG gate should already block)
"""
import logging
import math
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Default risk parameters
DEFAULT_RISK_PCT    = 0.015   # 1.5% per trade
MIN_RISK_PCT        = 0.005   # 0.5% (reduced when market is weak)
MAX_POSITION_PCT    = 0.12    # never more than 12% of portfolio in one stock
LOOKBACK_SIGNALS    = 10      # number of recent signals to evaluate portfolio health


def get_portfolio_health(db: Session) -> dict:
    """Check recent signal performance to gauge portfolio health.

    Returns:
        sl_hit_rate   : fraction of last N signals that hit stop-loss
        adjusted_risk : recommended risk % per trade based on health
        warning       : human-readable warning message or None
    """
    from app.models.signal import SignalTracking, BuySignal

    # Last N completed D+5 tracking entries
    rows = (
        db.query(SignalTracking)
        .filter(
            SignalTracking.tracking_day == 5,
            SignalTracking.is_filled == True,
        )
        .order_by(SignalTracking.id.desc())
        .limit(LOOKBACK_SIGNALS)
        .all()
    )

    if not rows:
        return {
            "sl_hit_rate": 0.0,
            "adjusted_risk": DEFAULT_RISK_PCT,
            "warning": None,
            "sample_size": 0,
        }

    sl_hits = sum(1 for r in rows if r.hit_stop_loss)
    sl_rate = sl_hits / len(rows)

    if sl_rate >= 0.70:
        adjusted = MIN_RISK_PCT
        warning = f"⚠️ SL hit rate {sl_rate:.0%} pada {len(rows)} signal terakhir — posisi dikurangi ke {MIN_RISK_PCT*100:.1f}% per trade"
    elif sl_rate >= 0.50:
        adjusted = DEFAULT_RISK_PCT * 0.5
        warning = f"⚡ SL hit rate {sl_rate:.0%} — posisi dikurangi ke {adjusted*100:.1f}% per trade"
    else:
        adjusted = DEFAULT_RISK_PCT
        warning = None

    return {
        "sl_hit_rate": round(sl_rate, 3),
        "adjusted_risk": round(adjusted, 4),
        "warning": warning,
        "sample_size": len(rows),
    }


def calculate_position_size(
    entry_price: float,
    stop_loss:   float,
    portfolio_value: float,
    risk_pct: Optional[float] = None,
) -> dict:
    """Calculate safe position size using fixed-fractional risk.

    Args:
        entry_price    : planned entry price (Rp)
        stop_loss      : planned stop-loss price (Rp)
        portfolio_value: total portfolio in IDR
        risk_pct       : override risk fraction (default DEFAULT_RISK_PCT)

    Returns dict with: lots, shares, position_idr, position_pct,
                       risk_idr, risk_pct, rr_ratio (to target_1 implied by 1:2)
    """
    if entry_price <= 0 or stop_loss <= 0 or portfolio_value <= 0:
        return {"error": "Invalid prices or portfolio value"}

    if stop_loss >= entry_price:
        return {"error": "stop_loss must be below entry_price"}

    rp = risk_pct if risk_pct is not None else DEFAULT_RISK_PCT
    risk_amount = portfolio_value * rp
    risk_per_share = entry_price - stop_loss

    if risk_per_share <= 0:
        return {"error": "No risk gap between entry and stop_loss"}

    # Ideal shares
    ideal_shares = risk_amount / risk_per_share

    # Round down to nearest lot (1 lot = 100 shares in IDX)
    lots = max(1, math.floor(ideal_shares / 100))

    # Cap at MAX_POSITION_PCT
    max_lots_by_pct = math.floor(portfolio_value * MAX_POSITION_PCT / entry_price / 100)
    lots = min(lots, max(1, max_lots_by_pct))

    shares       = lots * 100
    position_idr = shares * entry_price
    position_pct = position_idr / portfolio_value

    # Implied target at 1:2 risk-reward
    target_2rr   = entry_price + 2 * risk_per_share

    return {
        "lots":          lots,
        "shares":        shares,
        "position_idr":  round(position_idr),
        "position_pct":  round(position_pct * 100, 2),
        "risk_idr":      round(shares * risk_per_share),
        "risk_pct":      round(rp * 100, 2),
        "risk_per_share": round(risk_per_share, 2),
        "target_2rr":    round(target_2rr, 2),
        "stop_loss_pct": round((entry_price - stop_loss) / entry_price * 100, 2),
    }
