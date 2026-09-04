"""Telegram bot for sending buy signal notifications."""
import logging
from datetime import date

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models.signal import BuySignal
from app.models.stock import Stock

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def format_market_cap(mc: int | None) -> str:
    if not mc:
        return "N/A"
    if mc >= 1e12:
        return f"{mc / 1e12:.1f}T"
    if mc >= 1e9:
        return f"{mc / 1e9:.0f}B"
    return f"{mc / 1e6:.0f}M"


def send_telegram_message(text: str) -> bool:
    """Send a message via Telegram Bot API."""
    if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
        logger.warning("Telegram not configured, skipping notification")
        return False

    url = TELEGRAM_API.format(token=settings.TELEGRAM_BOT_TOKEN)
    try:
        resp = httpx.post(url, json={
            "chat_id": settings.TELEGRAM_CHAT_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }, timeout=30)
        if resp.status_code == 200:
            logger.info("Telegram message sent successfully")
            return True
        else:
            logger.error(f"Telegram API error: {resp.status_code} {resp.text}")
            return False
    except Exception as e:
        logger.error(f"Failed to send Telegram message: {e}")
        return False


def send_daily_signals(db: Session, signal_date: date | None = None):
    """Send today's buy signals + pre-pump alerts via Telegram."""
    from app.utils.ihsg_regime import get_ihsg_regime
    if signal_date is None:
        signal_date = date.today()

    # ── IHSG regime context ───────────────────────────────────────────────────
    try:
        is_bullish, regime, ihsg_close, ema50 = get_ihsg_regime()
        ihsg_margin = (ihsg_close - ema50) / ema50 * 100 if ema50 > 0 else 0
        regime_line = (
            f"📈 IHSG: {ihsg_close:,.0f} | EMA50: {ema50:,.0f} | "
            f"Regime: {'✅ Bullish' if is_bullish else '🚫 Bearish'} ({ihsg_margin:+.1f}%)"
        )
    except Exception:
        regime_line = "IHSG: data unavailable"

    # ── Buy signals ───────────────────────────────────────────────────────────
    signals = (
        db.query(BuySignal)
        .join(Stock)
        .filter(BuySignal.signal_date == signal_date)
        .order_by(BuySignal.total_score.desc())
        .all()
    )

    # ── Pre-pump signals ──────────────────────────────────────────────────────
    try:
        from app.models.prepump_signal import PrepumpSignal
        prepump = (
            db.query(PrepumpSignal)
            .join(Stock)
            .filter(PrepumpSignal.signal_date == signal_date)
            .order_by(PrepumpSignal.total_score.desc())
            .all()
        )
    except Exception:
        prepump = []

    # ── Accumulation signals ──────────────────────────────────────────────────
    try:
        from app.models.accumulation import AccumulationSignal
        acc_signals = (
            db.query(AccumulationSignal)
            .join(Stock)
            .filter(AccumulationSignal.signal_date == signal_date)
            .order_by(AccumulationSignal.total_score.desc())
            .limit(10)
            .all()
        )
    except Exception:
        acc_signals = []

    lines = [f"<b>IDX Signals — {signal_date}</b>"]
    lines.append(regime_line)
    lines.append("")

    # Pre-pump section (highest priority — enter before the move)
    if prepump:
        strong_pp = [p for p in prepump if p.confidence == "strong"]
        mod_pp    = [p for p in prepump if p.confidence == "moderate"]
        top_pp    = (strong_pp + mod_pp)[:8]
        lines.append(f"<b>🎯 PRE-PUMP (Smart Money Accumulation) — {len(prepump)} signals</b>")
        lines.append("<i>Enter BEFORE the move. Asing/Bandar sedang akumulasi.</i>")
        for p in top_pp:
            asing_tag  = f"Asing {p.asing_streak}d" if p.asing_streak and p.asing_streak >= 1 else ""
            bandar_tag = p.bandar_accdist or ""
            tags = " | ".join(t for t in [asing_tag, bandar_tag] if t)
            lines.append(
                f"  <b>{p.stock.ticker}</b> Score:{p.total_score:.0f} [{tags}] "
                f"Entry:{p.entry_price:,.0f} SL:{p.stop_loss:,.0f} TP:{p.target_1:,.0f}"
            )
        lines.append("")

    # Buy signals section
    if not signals:
        if not prepump:
            lines.append("No buy signals today.")
    else:
        strong   = [s for s in signals if s.confidence == "strong"]
        moderate = [s for s in signals if s.confidence == "moderate"]

        lines.append(f"<b>📊 BUY SIGNALS — {len(signals)} total</b>")

        premium_count = sum(1 for s in signals if s.premium_tier)
        if premium_count:
            lines.append(
                f"⭐ <i>{premium_count} sinyal PREMIUM (ATR&lt;2% + momentum 3bln&gt;10% + volume wajar) "
                f"— tier win rate tertinggi di backtest 26 tahun (57.4%)</i>"
            )

        if strong:
            lines.append("<b>Strong (score ≥55):</b>")
            for s in strong[:8]:
                mc = format_market_cap(s.market_cap)
                # 🔵 = confirmed by prior consolidation (raises base win5 42.6%->48.3%,
                # 26yr backtest) — only shown when not already ⭐ premium (premium
                # already implies top-tier; combining both showed no extra lift).
                tag = "⭐ " if s.premium_tier else ("🔵 " if s.pre_breakout_consolidation else "")
                lines.append(
                    f"  {tag}<b>{s.stock.ticker}</b> {s.total_score:.0f}pt | "
                    f"Entry:{s.entry_price:,.0f} TP:{s.target_1:,.0f} SL:{s.stop_loss:,.0f} | {mc}"
                )
            lines.append("")

        if moderate:
            lines.append("<b>Moderate (35-54):</b>")
            for s in moderate[:10]:
                tag = "⭐ " if s.premium_tier else ("🔵 " if s.pre_breakout_consolidation else "")
                lines.append(
                    f"  {tag}{s.stock.ticker} {s.total_score:.0f}pt | Entry:{s.entry_price:,.0f}"
                )
        lines.append("")

    # Accumulation watchlist — NOT a buy call. 26-year backtest (2026-06) showed
    # buying pre-breakout has no durable edge (win5≈41%, ≈baseline, negative in
    # bad markets); only buying AFTER a confirmed breakout does (52% win, +3.3%).
    # So this is a pre-breakout radar only: no score, no entry price, no TP/SL —
    # those implied a tradable edge that doesn't exist. Any of these stocks that
    # actually break out will surface on its own in the BUY SIGNALS section above.
    if acc_signals:
        lines.append(f"<b>📦 PANTAU (konsolidasi, belum breakout) — {len(acc_signals)}</b>")
        lines.append("<i>Bukan sinyal beli — radar saja. Beli setelah breakout (lihat BUY di atas).</i>")
        for a in acc_signals[:6]:
            bandar = f" [{a.bandar_accdist}]" if getattr(a, "bandar_accdist", None) else ""
            lines.append(f"  {a.stock.ticker}{bandar} — konsolidasi {a.consecutive_days}d")

    message = "\n".join(lines)
    if len(message) > 4000:
        message = message[:3990] + "\n..."

    send_telegram_message(message)


def send_live_signal_alert(new_signals: list[dict]) -> bool:
    """Send Telegram alert for newly detected live signals.

    Only called for signals that are appearing for the FIRST TIME today.
    Hanya kirim "strong" dan "moderate" — "watch" tidak perlu notif.
    """
    if not new_signals:
        return False

    # Filter out "watch" tier — terlalu banyak noise
    notif_signals = [s for s in new_signals if s.get("confidence") in ("strong", "moderate")]
    if not notif_signals:
        return False

    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Asia/Jakarta")).strftime("%H:%M WIB")

    lines = [f"<b>⚡ Live Signal Alert — {now}</b>"]
    lines.append(f"<i>{len(notif_signals)} saham baru terdeteksi</i>\n")

    for sig in notif_signals:
        conf_tag = "[STRONG]" if sig["confidence"] == "strong" else "[MOD]"
        lines.append(
            f"{conf_tag} <b>{sig['ticker']}</b> | Score: <b>{sig['total_score']:.0f}</b> | {sig['change_pct']:+.2f}%\n"
            f"   Harga: {sig['close']:,.0f} | Entry: {sig['entry']:,.0f} | SL: {sig['stop_loss']:,.0f} | TP: {sig['target_1']:,.0f}"
        )

    message = "\n".join(lines)
    if len(message) > 4000:
        message = message[:3990] + "\n..."

    return send_telegram_message(message)
