"""FastAPI application entry point."""
import logging
from contextlib import asynccontextmanager
from datetime import date
from typing import Optional

from fastapi import FastAPI, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.config import settings
from app.api.v1.router import api_router
from app.api.deps import get_db
from app.models.job import JobRun

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def _cleanup_stuck_jobs():
    """Mark any job stuck in 'running' as failed — happens when container restarts mid-job."""
    from app.database import SessionLocal
    from datetime import datetime
    db = SessionLocal()
    try:
        stuck = db.query(JobRun).filter(JobRun.status == "running").all()
        if stuck:
            for job in stuck:
                job.status = "failed"
                job.completed_at = datetime.now()
                job.error_details = '{"error": "Cleaned up at startup — process was interrupted by container restart"}'
            db.commit()
            logger.info(f"Startup cleanup: marked {len(stuck)} stuck jobs as failed")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _cleanup_stuck_jobs()
    # Auto-load Stockbit token from file into memory cache (survives container restarts)
    try:
        from app.services.stockbit_fetcher import get_token
        get_token()
        logger.info("Stockbit token pre-loaded from file/env")
    except Exception as e:
        logger.warning(f"Stockbit token pre-load failed: {e}")
    if settings.SCHEDULER_ENABLED:
        from app.workers.scheduler import init_scheduler
        init_scheduler()
        logger.info("Scheduler started")
    # Start Telegram bot polling (commands: /token, /status, /backfill_daily, etc.)
    try:
        from app.api.v1.telegram import start_polling
        start_polling()
        logger.info("Telegram polling started")
    except Exception as e:
        logger.warning(f"Telegram polling failed to start: {e}")
    yield
    if settings.SCHEDULER_ENABLED:
        from app.workers.scheduler import scheduler
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")


app = FastAPI(
    title="IDX Buy Signal API",
    description="Indonesian Stock Market Buy Signal & Analysis Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/api/v1/system/status")
def system_status(db: Session = Depends(get_db)):
    from app.models.stock import Stock
    last_job = db.query(JobRun).order_by(JobRun.id.desc()).first()
    total_stocks = db.query(Stock).filter(Stock.is_active == True).count()
    stocks_with_data = db.query(Stock).filter(Stock.last_price_date.isnot(None)).count()

    return {
        "status": "running",
        "scheduler_enabled": settings.SCHEDULER_ENABLED,
        "total_stocks": total_stocks,
        "stocks_with_data": stocks_with_data,
        "last_job": {
            "name": last_job.job_name,
            "status": last_job.status,
            "completed_at": last_job.completed_at.isoformat() if last_job.completed_at else None,
            "duration_seconds": last_job.duration_seconds,
        } if last_job else None,
    }


@app.get("/api/v1/system/jobs")
def list_jobs(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    jobs = db.query(JobRun).order_by(JobRun.id.desc()).limit(limit).all()
    return [{
        "id": j.id,
        "job_name": j.job_name,
        "status": j.status,
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "completed_at": j.completed_at.isoformat() if j.completed_at else None,
        "duration_seconds": j.duration_seconds,
        "stocks_processed": j.stocks_processed,
        "errors_count": j.errors_count,
    } for j in jobs]


@app.post("/api/v1/system/trigger/{job_name}")
def trigger_job(job_name: str):
    from app.workers.jobs import (
        job_fetch_daily_prices,
        job_generate_signals,
        job_update_tracking,
        job_fetch_fundamentals,
        job_send_telegram,
    )

    job_map = {
        "fetch_prices": job_fetch_daily_prices,
        "generate_signals": job_generate_signals,
        "update_tracking": job_update_tracking,
        "fetch_fundamentals": job_fetch_fundamentals,
        "send_telegram": job_send_telegram,
    }

    if job_name not in job_map:
        return {"error": f"Unknown job: {job_name}. Available: {list(job_map.keys())}"}

    import threading
    thread = threading.Thread(target=job_map[job_name], daemon=True)
    thread.start()

    return {"status": "triggered", "job_name": job_name}
