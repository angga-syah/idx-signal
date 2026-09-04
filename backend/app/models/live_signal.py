"""Live signal log — persisted intraday scan results."""
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String

from app.database import Base


class LiveSignalLog(Base):
    """One row per (ticker, scan run) where ticker passed signal threshold."""
    __tablename__ = "live_signal_logs"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    ticker = Column(String(10), nullable=False, index=True)
    scanned_at = Column(DateTime, nullable=False, default=datetime.now, index=True)

    total_score = Column(Float, nullable=False)
    technical_score = Column(Float, nullable=False)
    fundamental_score = Column(Float, nullable=False)
    confidence = Column(String(20), nullable=False)
    risk_level = Column(String(20), nullable=True)

    close = Column(Float, nullable=False)
    change_pct = Column(Float, nullable=False)
    volume = Column(BigInteger, nullable=False)
    entry = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    target_1 = Column(Float, nullable=False)
    target_2 = Column(Float, nullable=True)

    # True = first time this ticker appeared today (will trigger Telegram)
    is_new = Column(Boolean, default=False, nullable=False)

    # 4-layer scoring breakdown (added v2 — nullable for backwards compat)
    score_intraday    = Column(Float, nullable=True)   # Layer 2: 5-min bar confirmation (0-30)
    score_smart_money = Column(Float, nullable=True)   # Layer 3: multi-day foreign flow (0-20)
    ihsg_regime       = Column(String(20), nullable=True)  # bullish / bearish / unknown / backfill

    __table_args__ = (
        # Composite index for the common query pattern:
        # WHERE date(scanned_at) = today ORDER BY scanned_at ASC, total_score DESC
        Index("ix_live_signal_logs_scan_score", "scanned_at", "total_score"),
        # For per-ticker history lookups
        Index("ix_live_signal_logs_ticker_scan", "ticker", "scanned_at"),
    )
