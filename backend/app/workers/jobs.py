"""Scheduled job functions."""
import json
import logging
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.database import SessionLocal
from app.models.job import JobRun

logger = logging.getLogger(__name__)

# ── Stockbit fetch retry config ──────────────────────────────────────────────
_STOCKBIT_RETRY_MAX   = 20    # max job-level retry attempts
_STOCKBIT_RETRY_EVERY = 10    # minutes between retries
_STOCKBIT_RETRY_FILE  = Path("/app/data/stockbit_retry_state.json")


def _stockbit_retry_load() -> dict | None:
    """Load retry state, return None if missing or corrupt."""
    try:
        if _STOCKBIT_RETRY_FILE.exists():
            return json.loads(_STOCKBIT_RETRY_FILE.read_text())
    except Exception:
        pass
    return None


def _stockbit_retry_save(state: dict):
    try:
        _STOCKBIT_RETRY_FILE.parent.mkdir(parents=True, exist_ok=True)
        _STOCKBIT_RETRY_FILE.write_text(json.dumps(state, indent=2, default=str))
    except Exception as e:
        logger.warning("Could not save stockbit retry state: %s", e)
def _run_job(job_name: str, func):
    """Wrapper to run a job with logging and error tracking."""
    db = SessionLocal()
    job_run = JobRun(job_name=job_name, status="running")
    db.add(job_run)
    db.commit()

    start = time.time()
    try:
        result = func(db)
        duration = time.time() - start

        job_run.status = "success"
        job_run.completed_at = datetime.now()
        job_run.duration_seconds = round(duration, 2)

        if isinstance(result, tuple):
            job_run.stocks_processed = result[0]
            if len(result) > 1 and isinstance(result[1], list):
                job_run.errors_count = len(result[1])
                if result[1]:
                    job_run.error_details = json.dumps(result[1][:50])

        db.commit()
        logger.info(f"Job '{job_name}' completed in {duration:.1f}s")

    except Exception as e:
        duration = time.time() - start
        job_run.status = "failed"
        job_run.completed_at = datetime.now()
        job_run.duration_seconds = round(duration, 2)
        job_run.error_details = json.dumps({"error": str(e)})
        db.commit()
        logger.error(f"Job '{job_name}' failed after {duration:.1f}s: {e}")

    finally:
        db.close()


def job_fetch_daily_prices():
    from app.services.data_fetcher import fetch_all_prices

    def run(db):
        return fetch_all_prices(db, incremental=True)

    _run_job("daily_price_fetch", run)


def job_generate_signals():
    from app.services.signal_engine import generate_all_signals

    def run(db):
        # FIX: Gunakan H-1 (Kemarin) karena job jalan dini hari (besoknya)
        # Contoh: Jalan Sabtu 00:40 -> Signal Date = Jumat
        signal_date = date.today() - timedelta(days=1)
        logger.info(f"Generating signals for date: {signal_date} (Running at {datetime.now()})")
        return generate_all_signals(db, signal_date=signal_date)

    _run_job("daily_signal_generation", run)


def job_update_tracking():
    from app.services.signal_tracker import update_tracking

    def run(db):
        # FIX: Gunakan H-1 untuk tracking update
        as_of_date = date.today() - timedelta(days=1)
        logger.info(f"Updating tracking as of: {as_of_date}")
        count = update_tracking(db, as_of_date=as_of_date)
        return (count, [])

    _run_job("daily_tracking_update", run)


def job_fetch_fundamentals():
    from app.services.data_fetcher import fetch_all_fundamentals

    def run(db):
        return fetch_all_fundamentals(db)

    _run_job("weekly_fundamental_fetch", run)


def job_live_scan():
    """Run live signal scan every 5 min during market hours.
    Sends Telegram notification for new signals (first appearance today).
    """
    from app.utils.market_calendar import is_market_open
    if not is_market_open():
        logger.debug("Live scan skipped: market closed")
        return

    from app.services.live_fetcher import run_live_scan, get_live_cache
    from app.services.telegram_bot import send_live_signal_alert

    def run(db):
        count = run_live_scan(db)
        # Send Telegram for new signals
        cache = get_live_cache()
        new_signals = cache.get("new_signals", [])
        if new_signals:
            send_live_signal_alert(new_signals)
        return (count, [])

    _run_job("live_signal_scan", run)


def job_fetch_intraday_prices():
    """Refresh 5-min intraday prices with final EOD values (runs 00:01 WIB Tue-Sat).

    Uses H-1 (yesterday) because job runs after midnight — date.today() would be
    the new day, not the trading day we want to refresh.
    Overwrites live-scan candles with fully settled yfinance data.
    Also purges rows older than RETAIN_DAYS.
    """
    from app.services.intraday_fetcher import fetch_intraday_prices

    def run(db):
        target = date.today() - timedelta(days=1)
        logger.info(f"Refreshing intraday prices for {target} (H-1)")
        return fetch_intraday_prices(db, target_date=target)

    _run_job("intraday_price_fetch", run)


def job_generate_accumulation():
    """Generate accumulation signals (consolidation detection) after EOD signals."""
    from app.services.accumulation_engine import generate_accumulation_signals

    def run(db):
        signal_date = date.today() - timedelta(days=1)
        logger.info(f"Generating accumulation signals for date: {signal_date}")
        return generate_accumulation_signals(db, signal_date=signal_date)

    _run_job("daily_accumulation_scan", run)


def job_update_accumulation_tracking():
    """Fill AccumulationTracking rows whose target_date has passed."""
    from app.services.accumulation_tracker import update_accumulation_tracking

    def run(db):
        as_of_date = date.today() - timedelta(days=1)
        count = update_accumulation_tracking(db, as_of_date=as_of_date)
        return (count, [])

    _run_job("update_accumulation_tracking", run)


def job_fetch_foreign_flow():
    """Fetch net foreign flow from IDX for yesterday's trading date."""
    from app.services.idx_fetcher import fetch_foreign_flow

    def run(db):
        target = date.today() - timedelta(days=1)
        count, errors = fetch_foreign_flow(db, target)
        return (count, errors)

    _run_job("daily_foreign_flow_fetch", run)


def job_fetch_broker_flow():
    """Fetch per-broker transaction data from IDX for yesterday's trading date."""
    from app.services.broker_flow_fetcher import fetch_broker_flow

    def run(db):
        target = date.today() - timedelta(days=1)
        count, errors = fetch_broker_flow(db, target)
        return (count, errors)

    _run_job("daily_broker_flow_fetch", run)


def job_fetch_stockbit_broker(
    target_date: date | None = None,
    notify: bool = True,
    _retry_attempt: int = 1,
):
    """Fetch Stockbit broker flow + bandar detector for today's signal stocks.

    Runs at 17:30 WIB after market close.  On partial failure the retry state
    file is written so job_retry_stockbit_fetch picks it up every 10 minutes
    (max _STOCKBIT_RETRY_MAX attempts total).

    Notification policy:
      - attempt 1              : always notify (first result)
      - attempt 2 … max-1      : notify ONLY on success (no spam)
      - attempt max            : always notify (final result)
    """
    from app.services.stockbit_fetcher import fetch_and_store_broker_data, _get_signal_tickers
    from app.services.telegram_bot import send_telegram_message

    def run(db):
        target = target_date or date.today()
        t0 = time.time()

        # ── 1. Token check ────────────────────────────────────────────────────
        from app.services.stockbit_fetcher import get_token, _token_cache, _decode_jwt_exp
        from datetime import timezone as _tz

        token = get_token()
        if not token:
            logger.error("Stockbit fetch dibatalkan: token expired / tidak tersedia")
            if notify:
                try:
                    _ft = Path("/app/data/stockbit_token.txt")
                    _exp_str = ""
                    if _ft.exists():
                        _tok = _ft.read_text().strip()
                        _exp = _decode_jwt_exp(_tok)
                        if _exp:
                            _exp_str = f"\nExpired: {_exp.strftime('%Y-%m-%d %H:%M UTC')}"
                except Exception:
                    _exp_str = ""
                send_telegram_message(
                    f"❌ <b>Stockbit Fetch — {target} DIBATALKAN</b>\n"
                    f"🔑 Token expired / tidak tersedia.{_exp_str}\n\n"
                    f"Perbarui token:\n<code>/token YOUR_JWT_HERE</code>\n\n"
                    f"Setelah update, jalankan:\n<code>/fetch_stockbit {target}</code>"
                )
            return (0, ["token_expired"])

        # Warn if token expires within 3h (fetch will still run)
        _exp = _token_cache.get("expires_at")
        if _exp and _retry_attempt == 1:
            _now = datetime.now(_tz.utc)
            if _exp.tzinfo is None:
                _exp = _exp.replace(tzinfo=_tz.utc)
            _ttl_h = (_exp - _now).total_seconds() / 3600
            if 0 < _ttl_h < 3 and notify:
                send_telegram_message(
                    f"⚠️ <b>Token hampir expired ({_ttl_h:.1f}h)</b>\n"
                    f"Fetch tetap jalan, tapi perbarui segera:\n"
                    f"<code>/token YOUR_JWT_HERE</code>"
                )

        # ── 2. Backfill collision check ───────────────────────────────────────
        import os
        try:
            for f in os.listdir("/proc"):
                if not f.isdigit():
                    continue
                try:
                    cmdline = open(f"/proc/{f}/cmdline").read().replace("\x00", " ")
                    if "backfill_stockbit" in cmdline and "--daily" in cmdline:
                        logger.warning("Stockbit daily job: backfill masih jalan, skip")
                        if notify and _retry_attempt == 1:
                            send_telegram_message(
                                f"⚠️ <b>Stockbit Fetch — {target}</b>\n"
                                f"Backfill masih berjalan — fetch di-skip.\n"
                                f"Gunakan /fetch_stockbit setelah backfill selesai."
                            )
                        return (0, [])
                except Exception:
                    pass
        except Exception:
            pass

        # ── 3. Fetch ──────────────────────────────────────────────────────────
        all_tickers = _get_signal_tickers(db, target)
        count, success, errors = fetch_and_store_broker_data(db, target, tickers=all_tickers)

        elapsed = time.time() - t0
        mins, secs = divmod(int(elapsed), 60)
        no_access = len(all_tickers) - success - len(errors)

        # ── 4. Save / update retry state ──────────────────────────────────────
        _stockbit_retry_save({
            "date":          str(target),
            "attempt":       _retry_attempt,
            "next_retry_at": (datetime.now() + timedelta(minutes=_STOCKBIT_RETRY_EVERY)).isoformat(timespec="seconds"),
            "completed":     len(errors) == 0,
            "aborted":       False,
        })

        if errors:
            if _retry_attempt < _STOCKBIT_RETRY_MAX:
                logger.info(
                    "Stockbit fetch: %d errors (attempt %d/%d) — retry in %d min",
                    len(errors), _retry_attempt, _STOCKBIT_RETRY_MAX, _STOCKBIT_RETRY_EVERY,
                )
            else:
                logger.error(
                    "Stockbit fetch: %d errors — all %d attempts exhausted",
                    len(errors), _STOCKBIT_RETRY_MAX,
                )
        else:
            logger.info(
                "Stockbit fetch: %d stored, %d no_access (paywall), no errors (attempt %d)",
                success, no_access, _retry_attempt,
            )

        # ── 5. Notification ───────────────────────────────────────────────────
        _should_notify = notify and (
            _retry_attempt == 1
            or len(errors) == 0
            or _retry_attempt >= _STOCKBIT_RETRY_MAX
        )

        if _should_notify:
            title = f"📊 <b>Stockbit Fetch — {target}</b>"
            if _retry_attempt > 1:
                title += f" (retry {_retry_attempt}/{_STOCKBIT_RETRY_MAX})"
            lines = [
                title,
                f"⏱ {mins}m {secs}s | 📦 {len(all_tickers)} ticker",
                f"✅ Berhasil: {success}",
            ]
            if no_access > 0:
                lines.append(f"🔒 Tidak ada akses (paywall): {no_access}")
            if errors:
                no_data  = [e for e in errors if "no data"   in e.lower()]
                db_err   = [e for e in errors if "db error"  in e.lower()]
                auth_err = [e for e in errors if any(k in e.lower() for k in ("401","403","token","unauthorized"))]
                other_err = [e for e in errors if e not in no_data and e not in db_err and e not in auth_err]

                lines.append(f"❌ Gagal: {len(errors)}")
                if auth_err:
                    lines.append(f"  🔑 Auth/token: {len(auth_err)} — perbarui token!")
                if no_data:
                    lines.append(f"  📭 No data: {len(no_data)}")
                if db_err:
                    lines.append(f"  🗃 DB error: {len(db_err)}")
                if other_err:
                    lines.append(f"  ⚡ Lainnya: {len(other_err)}")
                    for e in other_err[:3]:
                        lines.append(f"    — {e[:80]}")
                lines.append("")
                if _retry_attempt < _STOCKBIT_RETRY_MAX:
                    remaining = _STOCKBIT_RETRY_MAX - _retry_attempt
                    lines.append(f"🔁 Auto-retry dalam {_STOCKBIT_RETRY_EVERY} menit ({remaining} percobaan tersisa)")
                else:
                    lines.append(f"🔴 Semua {_STOCKBIT_RETRY_MAX} percobaan habis!")
                    lines.append(f"Manual: <code>/fetch_stockbit {target}</code>")
                if len(errors) > len(all_tickers) * 0.7:
                    lines.append("⚠️ Mayoritas gagal — cek /status")
            else:
                if _retry_attempt > 1:
                    lines.append(f"🎉 Berhasil pada retry ke-{_retry_attempt}!")
            send_telegram_message("\n".join(lines))

        return (count, errors)

    _run_job("daily_stockbit_broker_fetch", run)


def job_retry_stockbit_fetch():
    """Auto-retry Stockbit fetch if last run had errors.

    Runs every 10 minutes. Reads the retry state file written by
    job_fetch_stockbit_broker.  Skips if:
      - No state file / already completed / already aborted
      - State is for a different date (stale)
      - Not yet time for next retry
      - Max attempts reached
      - Main fetch job is currently running (avoid overlap)
    """
    state = _stockbit_retry_load()
    if not state:
        return

    # Stale or already resolved
    if state.get("date") != str(date.today()):
        return
    if state.get("completed") or state.get("aborted"):
        return

    attempt = state.get("attempt", 1)

    # Max attempts reached — mark aborted
    if attempt >= _STOCKBIT_RETRY_MAX:
        state["aborted"] = True
        _stockbit_retry_save(state)
        return

    # Not yet time
    try:
        next_retry = datetime.fromisoformat(state["next_retry_at"])
        if datetime.now() < next_retry:
            return
    except Exception:
        pass  # malformed timestamp → proceed anyway

    # Don't overlap with a currently-running fetch
    db = SessionLocal()
    try:
        running = db.query(JobRun).filter(
            JobRun.job_name == "daily_stockbit_broker_fetch",
            JobRun.status   == "running",
        ).first()
        if running:
            logger.debug("job_retry_stockbit_fetch: main job still running, skip")
            return
    finally:
        db.close()

    target = date.fromisoformat(state["date"])
    next_attempt = attempt + 1
    logger.info(
        "Stockbit auto-retry: attempt %d/%d for %s",
        next_attempt, _STOCKBIT_RETRY_MAX, target,
    )
    job_fetch_stockbit_broker(
        target_date=target,
        notify=True,
        _retry_attempt=next_attempt,
    )


def job_check_stockbit_token():
    """Cek expiry token Stockbit tiap pagi — kirim alert jika < 24 jam tersisa.

    Jalan setiap hari (termasuk weekend — backfill juga butuh token).
    Threshold alert:
      - <= 3 jam : URGENT
      - <= 12 jam: WARNING (perbarui sebelum 17:30 di hari bursa)
      - <= 24 jam: INFO
    """
    from datetime import timezone as _tz

    from app.services.stockbit_fetcher import _token_cache, _decode_jwt_exp
    from app.services.telegram_bot import send_telegram_message

    now = datetime.now(_tz.utc)

    # Cari expiry: dari cache dulu, fallback ke file
    exp = _token_cache.get("expires_at")
    token_src = "cache"
    if not exp:
        token_file = Path("/app/data/stockbit_token.txt")
        if token_file.exists():
            tok = token_file.read_text().strip()
            if tok:
                exp = _decode_jwt_exp(tok)
                token_src = "file"

    if not exp:
        send_telegram_message(
            "🔑 <b>Stockbit Token: TIDAK DITEMUKAN</b>\n"
            "Token tidak ada di cache maupun file.\n"
            "Fetch 17:30 WIB hari ini akan GAGAL!\n\n"
            "Perbarui sekarang:\n<code>/token YOUR_JWT_HERE</code>\n\n"
            "<i>Ambil JWT dari Stockbit DevTools → Network → Authorization header</i>"
        )
        logger.warning("job_check_stockbit_token: no token found")
        return

    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=_tz.utc)
    ttl_h = (exp - now).total_seconds() / 3600
    exp_wib = exp.astimezone(ZoneInfo("Asia/Jakarta"))
    exp_str = exp_wib.strftime("%d %b %Y %H:%M WIB")

    if ttl_h <= 0:
        send_telegram_message(
            f"❌ <b>Stockbit Token: EXPIRED!</b>\n"
            f"Expired: {exp_str}\n"
            f"Fetch 17:30 WIB hari ini akan GAGAL!\n\n"
            f"Perbarui sekarang:\n<code>/token YOUR_JWT_HERE</code>\n\n"
            f"<i>Ambil JWT dari Stockbit DevTools → Network → Authorization header</i>"
        )
        logger.error("job_check_stockbit_token: token expired at %s", exp_str)
    elif ttl_h <= 3:
        send_telegram_message(
            f"🚨 <b>Token Stockbit — Sisa {ttl_h:.1f} jam!</b>\n"
            f"Expired: {exp_str}\n"
            f"Fetch 17:30 WIB hari ini BERISIKO GAGAL!\n\n"
            f"Perbarui segera:\n<code>/token YOUR_JWT_HERE</code>"
        )
        logger.warning("job_check_stockbit_token: token expires in %.1fh", ttl_h)
    elif ttl_h <= 12:
        send_telegram_message(
            f"⚠️ <b>Token Stockbit — Sisa {ttl_h:.1f} jam</b>\n"
            f"Expired: {exp_str}\n"
            f"Perbarui sebelum jam 17:30 WIB:\n<code>/token YOUR_JWT_HERE</code>"
        )
        logger.warning("job_check_stockbit_token: token expires in %.1fh", ttl_h)
    elif ttl_h <= 24:
        send_telegram_message(
            f"ℹ️ <b>Token Stockbit — Sisa {ttl_h:.1f} jam</b>\n"
            f"Expired: {exp_str}\n"
            f"Perbarui hari ini agar fetch besok tetap jalan:\n<code>/token YOUR_JWT_HERE</code>"
        )
        logger.info("job_check_stockbit_token: token expires in %.1fh", ttl_h)
    else:
        logger.info("job_check_stockbit_token: token OK, expires in %.1fh (%s)", ttl_h, exp_str)


def job_send_telegram():
    from app.services.telegram_bot import send_daily_signals

    def run(db):
        # FIX: Kirim sinyal tanggal kemarin (yang baru saja digenerate)
        signal_date = date.today() - timedelta(days=1)
        logger.info(f"Sending Telegram for signal date: {signal_date}")
        send_daily_signals(db, signal_date=signal_date)
        return (1, [])

    _run_job("telegram_notification", run)


def job_generate_ai_news():
    from app.services.ai_news_service import generate_news_for_signals

    def run(db):
        signal_date = date.today() - timedelta(days=1)
        return generate_news_for_signals(db, signal_date)

    _run_job("daily_ai_news_generation", run)


def job_fetch_corporate_actions():
    """Fetch all CA events from IDX + yfinance dividends and store to DB."""
    from app.services.idx_ca_fetcher import fetch_all_ca_to_db

    def run(db):
        return fetch_all_ca_to_db(db)

    _run_job("weekly_ca_fetch", run)


def job_generate_market_news():
    """Generate AI market brief for yesterday. Runs Tue-Fri 01:45 WIB (covers Mon-Thu trading)."""
    from app.services.market_news_service import generate_market_news

    def run(db):
        news_date = date.today() - timedelta(days=1)
        # Only generate for Mon-Thu trading days (weekday 0-3)
        if news_date.weekday() >= 4:  # Fri=4, Sat=5, Sun=6
            logger.info(f"Skipping market news: {news_date} is not a Mon-Thu trading day")
            return (0, [])
        result = generate_market_news(db, news_date)
        # If Gemini failed, retry once for any missing dates in past 3 days
        if not result:
            logger.warning(f"Market news generation failed for {news_date}, retrying backfill")
            from datetime import timedelta as td
            for delta in [2, 3]:
                backfill_date = date.today() - td(days=delta)
                if backfill_date.weekday() >= 5:
                    continue
                from app.models.market_news import MarketNews
                exists = db.query(MarketNews).filter(MarketNews.news_date == backfill_date).first()
                if not exists:
                    logger.info(f"Backfilling market news for {backfill_date}")
                    result = generate_market_news(db, backfill_date)
                    if result:
                        break
        return (1 if result else 0, [])

    _run_job("daily_market_news", run)


def job_snapshot_idx():
    """Snapshot IDX TradingSummary to DB at 17:00 WIB Mon-Fri."""
    from app.services.idx_snapshot_service import snapshot_idx_to_db

    def run(db):
        from datetime import date
        target = date.today()
        count, errors = snapshot_idx_to_db(db, target)
        return (count, errors)

    _run_job("idx_daily_snapshot", run)


def job_retry_price_fetch():
    """Re-fetch prices at 06:00 WIB to catch yfinance delays from the 00:30 job.

    yfinance sometimes returns NaN close prices for IDX stocks in the early morning
    fetch. This job re-runs incremental fetch only if the latest date has < 500 stocks,
    indicating incomplete data. Runs at 06:00 so that if data was incomplete, signals
    are regenerated and tracking updated BEFORE the 07:00 Telegram notification goes out.

    Chain on success: retry_price_fetch → generate_signals → generate_accumulation
                      → update_tracking → update_accumulation_tracking
    """
    from app.services.data_fetcher import fetch_all_prices
    from app.models.price import DailyPrice
    from sqlalchemy import func

    did_fetch = False

    def run(db):
        nonlocal did_fetch
        latest_date = db.query(func.max(DailyPrice.date)).scalar()
        if not latest_date:
            return (0, [])

        count = db.query(func.count(DailyPrice.id)).filter(DailyPrice.date == latest_date).scalar()
        if count >= 500:
            logger.info(f"Retry price fetch: {latest_date} already has {count} stocks, skipping")
            return (0, [])

        logger.info(f"Retry price fetch: {latest_date} only has {count} stocks — re-fetching")
        did_fetch = True
        return fetch_all_prices(db, incremental=True)

    _run_job("retry_price_fetch", run)

    # If we actually re-fetched prices, regenerate signals for missing stocks then
    # update tracking — all before the 07:00 Telegram send.
    # signal_engine and accumulation_engine both skip existing signals (upsert-safe),
    # so only stocks that were missing on the 01:00 run will get new signals added.
    if did_fetch:
        logger.info("Retry price fetch did work — regenerating signals and updating tracking")
        job_generate_signals()
        job_generate_accumulation()
        job_update_tracking()
        job_update_accumulation_tracking()


def job_update_prepump_tracking():
    """Update prepump signal breakout tracking (has_broken_out, breakout_date, breakout_pct)."""
    from app.services.prepump_tracker import update_prepump_tracking

    def run(db):
        count = update_prepump_tracking(db)
        return (count, [])

    _run_job("update_prepump_tracking", run)


def job_generate_prepump():
    """Detect pre-pump accumulation signals (Asing streak + Stockbit BandarDetector)."""
    from app.services.prepump_engine import generate_prepump_signals

    def run(db):
        signal_date = date.today() - timedelta(days=1)
        logger.info(f"Generating prepump signals for date: {signal_date}")
        count, errors = generate_prepump_signals(db, signal_date=signal_date)
        return (count, [f"errors: {errors}"] if errors else [])

    _run_job("daily_prepump_scan", run)


def job_backfill_live_signals():
    """Truncate live_signal_logs and backfill last 30 trading days from stored data."""
    from app.services.live_fetcher import backfill_live_signals

    def run(db):
        count = backfill_live_signals(db, days=30)
        return (count, [])

    _run_job("backfill_live_signals", run)


def job_sync_stocks():
    """Weekly: sync stock list with IDX via CF Worker — add new IPOs, deactivate delisted.

    After adding new stocks, automatically triggers intraday backfill so new stocks
    get 60 days of 5-min data immediately.
    """
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

    def run(db):
        from sqlalchemy import text
        from app.config import settings
        import httpx, time as _time

        proxy_url = getattr(settings, "IDX_PROXY_URL", "").rstrip("/")
        if not proxy_url:
            logger.warning("job_sync_stocks: IDX_PROXY_URL not set, skipping")
            return (0, ["IDX_PROXY_URL not set"])

        # ── Fetch last 3 days from CF Worker ─────────────────────────────────
        from datetime import date, timedelta
        def last_trading_days(n):
            days, d = [], date.today() - timedelta(days=1)
            while len(days) < n:
                if d.weekday() < 5:
                    days.append(d)
                d -= timedelta(days=1)
            return days

        combined = {}
        for d in reversed(last_trading_days(3)):
            try:
                resp = httpx.get(f"{proxy_url}?date={d}", timeout=30)
                resp.raise_for_status()
                for r in (resp.json().get("data") or []):
                    t = (r.get("StockCode") or "").strip().upper()
                    if t and len(t) <= 6:
                        combined[t] = {
                            "name":          (r.get("StockName") or "").strip(),
                            "delisting_date": (r.get("DelistingDate") or "").strip(),
                        }
                _time.sleep(0.5)
            except Exception as e:
                logger.warning(f"job_sync_stocks: fetch {d} failed: {e}")

        if not combined:
            return (0, ["No IDX data fetched"])

        # ── Compare with DB ───────────────────────────────────────────────────
        db_rows   = db.execute(text("SELECT ticker, is_active FROM stocks")).fetchall()
        db_active = {r[0] for r in db_rows if r[1]}
        db_all    = {r[0] for r in db_rows}

        new_tickers   = [t for t in combined if t not in db_all]
        delisting_now = [t for t in combined if combined[t]["delisting_date"] and t in db_active]

        added = deactivated = updated_names = 0
        errors = []

        # Get default sector
        default_sid = db.execute(text(
            "SELECT id FROM sectors WHERE name='Industrials' LIMIT 1"
        )).scalar() or 1

        for t in sorted(new_tickers):
            try:
                db.execute(text("""
                    INSERT INTO stocks (ticker, yf_ticker, name, sector_id, is_active, created_at, updated_at)
                    VALUES (:t, :yf, :name, :sid, true, now(), now())
                    ON CONFLICT (ticker) DO NOTHING
                """), {"t": t, "yf": f"{t}.JK", "name": combined[t]["name"] or t, "sid": default_sid})
                added += 1
                logger.info(f"job_sync_stocks: added {t} — {combined[t]['name']}")
            except Exception as e:
                errors.append(f"add_{t}: {e}")

        for t in sorted(delisting_now):
            db.execute(text(
                "UPDATE stocks SET is_active=false, updated_at=now() WHERE ticker=:t"
            ), {"t": t})
            deactivated += 1
            logger.info(f"job_sync_stocks: deactivated {t} (IDX delisting date set)")

        # Update names for existing stocks
        for t, info in combined.items():
            if t in db_all and info["name"]:
                db.execute(text(
                    "UPDATE stocks SET name=:name, updated_at=now() WHERE ticker=:t AND name != :name"
                ), {"name": info["name"], "t": t})
                updated_names += 1

        db.commit()
        logger.info(f"job_sync_stocks done: +{added} new, -{deactivated} delisted, ~{updated_names} names")

        # ── Trigger intraday backfill if new stocks were added ────────────────
        if added > 0:
            from app.services.intraday_fetcher import backfill_intraday_new_stocks
            rows, errs = backfill_intraday_new_stocks(db)
            logger.info(f"job_sync_stocks: intraday backfill {rows} rows for {added} new stocks")
            errors.extend(errs)

        return (added + deactivated, errors)

    _run_job("sync_stocks", run)


def job_backfill_intraday():
    """One-shot: backfill 60d of 5-min data for stocks with no intraday records."""
    def run(db):
        from app.services.intraday_fetcher import backfill_intraday_new_stocks
        return backfill_intraday_new_stocks(db)

    _run_job("backfill_intraday", run)


def job_scan_ara(notify: bool = True):
    """Scan ARA candidates at 03:00 WIB (Tue-Sat) using yesterday's settled EOD data.

    Runs after all nightly fetches: daily_prices (00:30), foreign_flows (01:10),
    broker_flows IDX (01:15). Stockbit broksum from 17:30 is already in DB.
    Stores results to ara_signals table (queryable by scan_date like buy signals).
    Sends Telegram alert for MEDIUM+ confidence only.
    """
    from app.services.ara_detector import scan_ara_candidates, generate_ara_analysis
    from app.services.telegram_bot import send_telegram_message
    from app.utils.market_calendar import is_trading_day

    # target = yesterday (job runs at 03:00 which is technically the next calendar day)
    target = date.today() - timedelta(days=1)

    if not is_trading_day(target):
        logger.debug("job_scan_ara: %s bukan hari bursa, skip", target)
        return

    def run(db):
        candidates = scan_ara_candidates(db, scan_date=target, save_to_db=True)

        # Cache via API cache file
        import json
        from pathlib import Path
        cache_file = Path("/app/data/ara_cache.json")
        ai_analysis = generate_ara_analysis(candidates) if candidates else None
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps({
                "scan_date":   target.isoformat(),
                "candidates":  candidates,
                "ai_analysis": ai_analysis,
            }, default=str))
        except Exception as e:
            logger.warning("ARA: could not save cache: %s", e)

        if notify and candidates:
            _send_ara_telegram(candidates, ai_analysis, target)
        elif notify:
            logger.info("ARA scan: no candidates above threshold")

        return (len(candidates), [])

    _run_job("ara_scan", run)


def _send_ara_telegram(candidates: list, ai_analysis, scan_date):
    """Send ARA candidate Telegram message — MEDIUM+ only for higher precision."""
    from app.services.telegram_bot import send_telegram_message
    from app.services.ara_detector import ara_limit_pct

    high   = [c for c in candidates if c["confidence"] == "high"]
    medium = [c for c in candidates if c["confidence"] == "medium"]
    watch  = [c for c in candidates if c["confidence"] == "watch"]

    # Only show MEDIUM+ in Telegram (precision ~25% vs ~13% for all)
    top_candidates = [c for c in candidates if c["confidence"] in ("high", "medium")]
    if not top_candidates:
        top_candidates = candidates[:3]  # fallback: show best 3 if none qualify

    lines = [
        f"⚡ <b>ARA Candidates — {scan_date}</b>",
        f"🔴 High: {len(high)} | 🟡 Medium: {len(medium)} | 👁 Watch: {len(watch)} (tersimpan di /ara)",
        "",
    ]

    # Show top 8 MEDIUM+ candidates
    for c in top_candidates[:8]:
        conf_icon = {"high": "🔴", "medium": "🟡", "watch": "👁"}.get(c["confidence"], "")
        combo_tag = " ⚡combo" if c.get("combo_bonus", 0) > 0 else ""
        lines.append(
            f"{conf_icon} <b>{c['ticker']}</b> ({c['stock_name'][:15]}) "
            f"score={c['total_score']}{combo_tag} | +{c['today_gain_pct']:.1f}% | "
            f"vol {c['volume_ratio']:.1f}x | asing {c['asing_streak']}d | "
            f"ARA Rp{c['ara_price']:,.0f} (+{c['ara_limit_pct']:.0f}%)"
        )

    if len(top_candidates) > 8:
        lines.append(f"... +{len(top_candidates)-8} lainnya di /ara")

    if ai_analysis:
        lines.append("")
        lines.append("🤖 <b>AI Analysis:</b>")
        lines.append(ai_analysis[:600])  # truncate for Telegram

    send_telegram_message("\n".join(lines))


def job_generate_ai_analysis():
    """Generate AI daily stock analysis at 04:00 WIB (Tue-Sat).

    Collects candidates from prepump + ARA + accumulation signals (raw data, not scores),
    sends to AI (gpt-oss-120b free / gemini-2.5-pro fallback), stores results,
    and sends top picks to Telegram.

    Only runs if AI_ANALYSIS_ENABLED=true in settings.
    """
    from app.config import settings
    if not settings.AI_ANALYSIS_ENABLED:
        logger.debug("job_generate_ai_analysis: AI_ANALYSIS_ENABLED=false, skip")
        return

    from app.utils.market_calendar import is_trading_day

    target = date.today() - timedelta(days=1)

    if not is_trading_day(target):
        logger.debug("job_generate_ai_analysis: %s bukan hari bursa, skip", target)
        return

    def run(db):
        from app.services.ai_analyst import run_ai_analysis, send_telegram_summary
        parsed = run_ai_analysis(db, target_date=target)
        if parsed:
            parsed["_model"] = settings.AI_ANALYSIS_MODEL or "AI"
            send_telegram_summary(parsed, target)
        return (1 if parsed else 0, [])

    _run_job("ai_analysis", run)


def job_verify_data_completeness(lookback_days: int = 7):
    """Catch silently-skipped trading days (e.g. the local Stockbit auto-grabber's
    session died and nobody noticed until a fetch failure). Runs twice daily
    (18:30 after the normal 17:30 fetch, and 09:30 as a morning double-check).

    For each trading day in the last `lookback_days`:
      - if Stockbit broker data (source='stockbit') is missing and a token is
        available, backfill it right away and regenerate that day's signals
        (buy + accumulation) if they're also missing;
      - if no token is available, just report the gap — job_check_stockbit_token
        already alerts about the token itself, this only reports the DATA gap.

    Sends one summary Telegram message: "all clear" or the list of gaps found /
    fixed, so a skipped day is caught within hours, not discovered later via a
    failed fetch notification.
    """
    from sqlalchemy import text as _sql
    from app.utils.market_calendar import is_trading_day
    from app.services.stockbit_fetcher import get_token, fetch_and_store_broker_data, _get_signal_tickers
    from app.services.telegram_bot import send_telegram_message

    def run(db):
        today = date.today()
        days = []
        d = today - timedelta(days=1)
        while len(days) < lookback_days:
            if is_trading_day(d):
                days.append(d)
            d -= timedelta(days=1)
        days.reverse()

        gaps, fixed, unfixed = [], [], []

        for day in days:
            has_stockbit = db.execute(_sql(
                "SELECT 1 FROM broker_flows WHERE date=:d AND source='stockbit' LIMIT 1"
            ), {"d": day}).first()
            if has_stockbit:
                continue

            gaps.append(day)
            token = get_token()
            if not token:
                unfixed.append(day)
                continue

            try:
                tickers = _get_signal_tickers(db, day)
                _rows, tickers_stored, errors = fetch_and_store_broker_data(db, day, tickers=tickers)
                if tickers_stored > 0:
                    fixed.append((day, tickers_stored))
                    # Regenerate that day's signals if they're missing too —
                    # bandarmologi/accumulation scoring depends on broker data.
                    has_buy = db.execute(_sql(
                        "SELECT 1 FROM buy_signals WHERE signal_date=:d LIMIT 1"
                    ), {"d": day}).first()
                    if not has_buy:
                        from app.services.signal_engine import generate_all_signals
                        from app.services.accumulation_engine import generate_accumulation_signals
                        generate_all_signals(db, signal_date=day)
                        generate_accumulation_signals(db, signal_date=day)
                else:
                    unfixed.append(day)
            except Exception as e:
                logger.error("data-completeness backfill failed for %s: %s", day, e)
                unfixed.append(day)

        if not gaps:
            logger.info("data-completeness check: no gaps in last %d trading days", lookback_days)
            return (len(days), [])

        lines = [f"🔎 <b>Cek kelengkapan data ({lookback_days} hari bursa terakhir)</b>"]
        if fixed:
            lines.append("✅ Auto-backfilled: " + ", ".join(f"{d} ({n} ticker)" for d, n in fixed))
        if unfixed:
            lines.append("❌ Masih bolong (token mati / gagal): " + ", ".join(str(d) for d in unfixed))
            lines.append("Jalankan di PC: <code>python grab_token.py --login</code>, lalu <code>/fetch_stockbit YYYY-MM-DD</code>")
        send_telegram_message("\n".join(lines))

        return (len(days), [str(d) for d in unfixed])

    _run_job("data_completeness_check", run)