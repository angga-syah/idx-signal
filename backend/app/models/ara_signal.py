"""ARA Signal model — daily scan results stored per trading day."""
from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey,
    Index, Integer, String, UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database import Base


class AraSignal(Base):
    """One row per (ticker, scan_date) that passed the ARA threshold."""
    __tablename__ = "ara_signals"

    id         = Column(Integer, primary_key=True, index=True)
    stock_id   = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    ticker     = Column(String(10), nullable=False, index=True)
    scan_date  = Column(Date, nullable=False, index=True)
    created_at = Column(DateTime, server_default=func.now())

    # Score
    total_score        = Column(Integer, nullable=False)
    confidence         = Column(String(10), nullable=False)  # high / medium / watch
    score_momentum     = Column(Integer, nullable=True)
    score_volume       = Column(Integer, nullable=True)
    score_smart_money  = Column(Integer, nullable=True)
    score_technical    = Column(Integer, nullable=True)
    score_broksum      = Column(Integer, nullable=True)
    combo_bonus        = Column(Integer, nullable=True, default=0)

    # Price info
    close           = Column(Float, nullable=False)
    today_gain_pct  = Column(Float, nullable=True)
    ara_limit_pct   = Column(Float, nullable=True)
    ara_price       = Column(Float, nullable=True)
    volume_ratio    = Column(Float, nullable=True)

    # Details
    asing_streak         = Column(Integer, nullable=True)
    has_prepump          = Column(Boolean, default=False)
    consecutive_up_days  = Column(Integer, nullable=True)
    broke_20d_high       = Column(Boolean, nullable=True)
    pct_from_52w_high    = Column(Float, nullable=True)
    stretch_3d           = Column(Float, nullable=True)   # 3-day gain / ara_limit
    broksum_hhi          = Column(Float, nullable=True)
    pattern_a_active     = Column(Boolean, nullable=True)
    days_since_ara       = Column(Integer, nullable=True)

    __table_args__ = (
        UniqueConstraint("ticker", "scan_date", name="uq_ara_signals_ticker_date"),
        Index("ix_ara_signals_scan_date", "scan_date"),
        Index("ix_ara_signals_ticker_date", "ticker", "scan_date"),
    )
