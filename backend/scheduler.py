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
        job_fetch_intraday_prices,
        job_generate_ai_news,
        job_fetch_corporate_actions,
        job_generate_market_news,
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

    # 2c. Generate AI news at 01:40 WIB (after accumulation, before tracking)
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

    # 6. Fetch 5-min intraday prices after market close (18:00 WIB Mon-Fri)
    # Live scan already saves intraday bars throughout the day.
    # This job runs once after close as a backstop + cleanup (purge rows > 60 days).
    scheduler.add_job(
        job_fetch_intraday_prices,
        CronTrigger(hour=18, minute=0, day_of_week="mon-fri", timezone=settings.TIMEZONE),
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
        CronTrigger(hour=1, minute=45, day_of_week="tue-fri", timezone=settings.TIMEZONE),
        id="daily_market_news",
        max_instances=1,
        misfire_grace_time=3600,
        replace_existing=True,
    )

    scheduler.start()
    logger.info("Scheduler started with corrected schedule (Tue-Sat) for IDX")