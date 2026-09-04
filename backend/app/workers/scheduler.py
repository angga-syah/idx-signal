"""APScheduler setup for daily jobs."""
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(timezone=settings.TIMEZONE)


def init_scheduler():
    """Initialize and start the scheduler with all jobs."""
    from app.workers.jobs import (
        job_fetch_daily_prices,
        job_generate_signals,
        job_generate_accumulation,
        job_update_tracking,
        job_update_accumulation_tracking,
        job_fetch_fundamentals,
        job_send_telegram,
        job_live_scan,
        job_fetch_foreign_flow,
        job_fetch_broker_flow,
        job_fetch_stockbit_broker,
        job_check_stockbit_token,
        job_fetch_intraday_prices,
        job_generate_ai_news,
        job_fetch_corporate_actions,
        job_generate_market_news,
        job_snapshot_idx,
        job_retry_price_fetch,
        job_generate_prepump,
        job_update_prepump_tracking,
        job_sync_stocks,
        job_retry_stockbit_fetch,
        job_scan_ara,
        job_generate_ai_analysis,
        job_verify_data_completeness,
    )

    # 1. Fetch daily prices at 00:00 WIB (Tuesday-Saturday)
    # Selasa 00:00 mengambil data final hari Senin, dst.
    # Sabtu 00:00 mengambil data final hari Jumat.
    scheduler.add_job(
        job_fetch_daily_prices,
        CronTrigger(hour=0, minute=30, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_price_fetch",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 2. Generate signals at 00:30 WIB (Tuesday-Saturday)
    # Memberi waktu 30 menit setelah fetch harga agar database settle.
    scheduler.add_job(
        job_generate_signals,
        CronTrigger(hour=1, minute=0, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_signal_generation",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 2b. Generate accumulation signals at 01:20 WIB (after EOD signals)
    scheduler.add_job(
        job_generate_accumulation,
        CronTrigger(hour=1, minute=20, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_accumulation_scan",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 2c. Generate pre-pump signals at 01:25 WIB (after accumulation, before tracking)
    # Uses Asing streak from foreign_flows + Stockbit BandarDetector to detect
    # smart money accumulation BEFORE price breakout.
    scheduler.add_job(
        job_generate_prepump,
        CronTrigger(hour=1, minute=25, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_prepump_scan",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 2e. Update prepump breakout tracking at 02:30 WIB (after main tracking)
    scheduler.add_job(
        job_update_prepump_tracking,
        CronTrigger(hour=2, minute=30, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="update_prepump_tracking",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 2d. Generate AI news at 01:40 WIB (after accumulation, before tracking)
    scheduler.add_job(
        job_generate_ai_news,
        CronTrigger(hour=1, minute=40, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_ai_news",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 3. Update tracking at 01:30 WIB (Tuesday-Saturday)
    # Mengecek performa sinyal hari-hari sebelumnya.
    scheduler.add_job(
        job_update_tracking,
        CronTrigger(hour=1, minute=30, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_tracking_update",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 3b. Update accumulation tracking at 01:35 WIB (Tuesday-Saturday)
    scheduler.add_job(
        job_update_accumulation_tracking,
        CronTrigger(hour=1, minute=35, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_acc_tracking_update",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 4. Fetch fundamentals weekly (Saturday 02:00 WIB)
    scheduler.add_job(
        job_fetch_fundamentals,
        CronTrigger(day_of_week="sat", hour=2, minute=0, timezone=settings.TIMEZONE),
        id="weekly_fundamental_fetch",
        max_instances=1,
        misfire_grace_time=7200,
        replace_existing=True,
    )

    # 4b. Fetch corporate actions daily (Tue-Sat 03:00 WIB) — catches mid-week announcements
    scheduler.add_job(
        job_fetch_corporate_actions,
        CronTrigger(hour=3, minute=0, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_ca_fetch",
        max_instances=1,
        misfire_grace_time=7200,
        replace_existing=True,
    )

    # 5. Send Telegram at 07:00 WIB (Tuesday-Saturday)
    # Mengirim hasil analisa sebelum market buka.
    # Note: Notifikasi hari Sabtu berisi analisa data hari Jumat (untuk persiapan trading Senin).
    scheduler.add_job(
        job_send_telegram,
        CronTrigger(hour=7, minute=0, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="telegram_notification",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 5b. Fetch foreign flow at 01:10 WIB (after price fetch, before signals)
    scheduler.add_job(
        job_fetch_foreign_flow,
        CronTrigger(hour=1, minute=10, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_foreign_flow_fetch",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 5c. Fetch broker flow at 01:15 WIB (after foreign flow, before signals)
    # GetBrokerSummary — per-broker breakdown for bandarmologi scoring.
    # IDX often doesn't publish final broker data until after 06:00 so a retry
    # runs at 09:00 WIB (before ARA scan at 16:45) to ensure fresh data.
    scheduler.add_job(
        job_fetch_broker_flow,
        CronTrigger(hour=1, minute=15, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_broker_flow_fetch",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 5d. Retry broker flow at 09:00 WIB — catches IDX data that wasn't ready at 01:15
    scheduler.add_job(
        job_fetch_broker_flow,
        CronTrigger(hour=9, minute=0, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_broker_flow_retry",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 6. Fetch 5-min intraday prices at 00:00 WIB (Tue-Sat)
    # Runs at midnight after data is fully settled. Overwrites live-scan candles
    # with final EOD values from yfinance. Also purges rows older than RETAIN_DAYS.
    scheduler.add_job(
        job_fetch_intraday_prices,
        CronTrigger(hour=0, minute=1, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="intraday_price_fetch",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 7. Live signal scan every 5 minutes (market_calendar.is_market_open() handles skip)
    scheduler.add_job(
        job_live_scan,
        CronTrigger(minute="*/5", timezone=settings.TIMEZONE),
        id="live_signal_scan",
        max_instances=1,
        misfire_grace_time=60,
        replace_existing=True,
    )

    # 8. Generate AI market brief at 01:45 WIB (Tue-Fri, covers Mon-Thu trading days)
    scheduler.add_job(
        job_generate_market_news,
        CronTrigger(hour=1, minute=45, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_market_news",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 8b. Fetch Stockbit broker flow at 17:30 WIB (Mon-Fri, after market close)
    # Fetches all ~958 active stocks (STOCKBIT_FETCH_ALL_STOCKS=true in .env).
    scheduler.add_job(
        job_fetch_stockbit_broker,
        CronTrigger(hour=17, minute=30, day_of_week="mon-fri", timezone=settings.TIMEZONE),
        id="daily_stockbit_broker_fetch",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 8c. Check Stockbit token at 09:00 WIB every day — Telegram alert if expiring soon.
    # Alerts at <=24h (info), <=12h (warning), <=3h (urgent), expired (critical).
    # Gives user enough time to paste /token before the 17:30 fetch.
    scheduler.add_job(
        job_check_stockbit_token,
        CronTrigger(hour=9, minute=0, timezone=settings.TIMEZONE),
        id="daily_stockbit_token_check",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 9. Snapshot IDX TradingSummary at 17:00 WIB (Mon-Fri)
    scheduler.add_job(
        job_snapshot_idx,
        CronTrigger(hour=17, minute=0, day_of_week="mon-fri", timezone=settings.TIMEZONE),
        id="idx_daily_snapshot",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 10. Retry price fetch at 06:00 WIB (Tue-Sat) — catches yfinance delays
    # Runs BEFORE 07:00 Telegram so Telegram always uses complete data.
    # Only re-fetches if latest date has < 500 stocks (incomplete data from 00:30 job).
    # On success chains: regenerate signals → regenerate accumulation → update tracking.
    scheduler.add_job(
        job_retry_price_fetch,
        CronTrigger(hour=6, minute=0, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="retry_price_fetch",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 11. Weekly stock list sync (Sunday 23:00 WIB) — add new IPOs, deactivate delisted
    # Runs Sunday night so new stocks have EOD + intraday data before Monday market open.
    # After adding new stocks, automatically triggers backfill_intraday_new_stocks().
    scheduler.add_job(
        job_sync_stocks,
        CronTrigger(day_of_week="sun", hour=23, minute=0, timezone=settings.TIMEZONE),
        id="weekly_stock_sync",
        max_instances=1,
        misfire_grace_time=7200,
        replace_existing=True,
    )

    # 8d. Retry Stockbit broker fetch setiap 10 menit (Mon-Fri, all day)
    scheduler.add_job(
        job_retry_stockbit_fetch,
        CronTrigger(minute="*/10", day_of_week="mon-fri", timezone=settings.TIMEZONE),
        id="stockbit_fetch_retry",
        max_instances=1,
        misfire_grace_time=300,
        replace_existing=True,
    )

    # 12. ARA candidate scan at 03:00 WIB (Tue-Sat, like all other nightly jobs)
    # Runs after all data is settled: daily_prices (00:30), foreign_flows (01:10),
    # broker_flows IDX (01:15), Stockbit broksum (17:30 previous day in DB).
    # Uses EOD prices directly — no intraday fallback needed.
    # Sends Telegram alert (MEDIUM+ only) + stores to ara_signals table.
    scheduler.add_job(
        job_scan_ara,
        CronTrigger(hour=3, minute=0, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="ara_daily_scan",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 13. AI daily analysis at 04:00 WIB (after ARA scan 03:00, before Telegram 07:00)
    # Only runs if AI_ANALYSIS_ENABLED=true. Primary: gpt-oss-120b (free).
    scheduler.add_job(
        job_generate_ai_analysis,
        CronTrigger(hour=4, minute=0, day_of_week="tue-sat", timezone=settings.TIMEZONE),
        id="daily_ai_analysis",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    # 14. Data completeness check — catches silently-skipped trading days (e.g.
    # the local Stockbit auto-grabber's session died and nobody noticed).
    # Runs 18:30 WIB (after 17:30 fetch, Mon-Fri) and 09:30 WIB (morning double
    # check, every day) — auto-backfills if a token is available, else alerts.
    scheduler.add_job(
        job_verify_data_completeness,
        CronTrigger(hour=18, minute=30, day_of_week="mon-fri", timezone=settings.TIMEZONE),
        id="data_completeness_evening",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )
    scheduler.add_job(
        job_verify_data_completeness,
        CronTrigger(hour=9, minute=30, timezone=settings.TIMEZONE),
        id="data_completeness_morning",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    scheduler.start()
    logger.info("Scheduler started with corrected schedule (Tue-Sat) for IDX")