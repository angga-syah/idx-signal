"""IHSG market regime detector — cached, shared across all signal engines.

Gate rule: IHSG < EMA50 → bearish → block all buy/accumulation/prepump signals.
Cache TTL: 6 hours (one yfinance call per half-trading-session).
Fail-open: on yfinance error defaults to (True, "unknown") so signals keep running.

Mar-Apr 2025 data proved: every signal type fails in bear market. Hard gate is
the single highest-impact improvement to avoid capital destruction.
"""
import logging
from datetime import datetime, timedelta
from typing import Tuple

logger = logging.getLogger(__name__)

_cache: dict = {}
_CACHE_TTL_SECONDS = 6 * 3600   # 6 hours
_ERROR_TTL_SECONDS = 30 * 60    # 30 min retry on error


def get_ihsg_regime() -> Tuple[bool, str, float, float]:
    """Return (is_bullish, regime_label, ihsg_close, ema50_value).

    is_bullish  : True if IHSG > EMA50 (safe to trade), False = bear market
    regime_label: "bullish" | "bearish" | "unknown" (on fetch error)
    ihsg_close  : latest IHSG close price
    ema50_value : 50-day EMA of IHSG close

    Caches result for 6 hours; on error caches for 30 min then retries.
    Always fails open (True, "unknown") so one yfinance glitch can't silence all signals.
    """
    global _cache

    now = datetime.now()
    cached_ts = _cache.get("ts")
    if cached_ts and (now - cached_ts).total_seconds() < _cache.get("ttl", _CACHE_TTL_SECONDS):
        return _cache["result"]

    try:
        import yfinance as yf

        df = yf.download(
            "^JKSE",
            period="6mo",
            interval="1d",
            progress=False,
            auto_adjust=True,
        )
        if df.empty:
            raise ValueError("Empty IHSG data returned by yfinance")

        close = df["Close"].squeeze().dropna()
        if len(close) < 50:
            raise ValueError(f"Only {len(close)} IHSG bars — need ≥50 for EMA50")

        ema50       = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
        ihsg_close  = float(close.iloc[-1])
        is_bullish  = ihsg_close > ema50
        regime      = "bullish" if is_bullish else "bearish"
        margin_pct  = (ihsg_close - ema50) / ema50 * 100

        logger.info(
            "IHSG regime: %s | Close=%.0f EMA50=%.0f Margin=%+.1f%%",
            regime.upper(), ihsg_close, ema50, margin_pct,
        )

        result = (is_bullish, regime, ihsg_close, ema50)
        _cache = {"result": result, "ts": now, "ttl": _CACHE_TTL_SECONDS}
        return result

    except Exception as exc:
        logger.warning(
            "IHSG regime fetch failed (%s) — defaulting to BULLISH (fail-open)", exc
        )
        result = (True, "unknown", 0.0, 0.0)
        # Short TTL on error so we retry sooner
        _cache = {"result": result, "ts": now, "ttl": _ERROR_TTL_SECONDS}
        return result


def invalidate_ihsg_cache() -> None:
    """Force a fresh IHSG fetch on the next call (e.g. after manual override)."""
    global _cache
    _cache = {}
