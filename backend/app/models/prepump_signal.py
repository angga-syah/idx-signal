"""Pre-pump signal model.

Detects stocks where smart money (Asing/institutional brokers) is accumulating
BEFORE the price breaks out — the ideal entry point is steps 1-2 of the bandar
cycle, not step 3 (after breakout when bandar is distributing to retail).

Trigger criteria (any combination scoring >= 40):
  1. Asing net buy streak 3+ consecutive days (primary)
  2. OR Stockbit BandarDetector "Acc" / "Strong Acc"
  3. AND price in tight range — hasn't broken out yet
  4. AND volume trending upward (accumulation volume)
  5. AND stock is above MA20 (in uptrend context)
"""
from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey,
    Index, Integer, String, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class PrepumpSignal(Base):
    __tablename__ = "prepump_signals"

    id           = Column(Integer, primary_key=True, index=True)
    stock_id     = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    signal_date  = Column(Date, nullable=False, index=True)
    generated_at = Column(DateTime, server_default=func.now())

    # ── Composite score ───────────────────────────────────────────────────────
    total_score  = Column(Float,   nullable=False, default=0)
    confidence   = Column(String(20), nullable=False)  # "strong" / "moderate" / "watch"

    # ── Smart money factors ───────────────────────────────────────────────────
    asing_streak        = Column(Integer, nullable=True)   # consecutive Asing net-buy days
    asing_net_value     = Column(Float,   nullable=True)   # IDR net buy on latest day
    bandar_accdist      = Column(String(30), nullable=True) # Stockbit: "Acc" / "Strong Acc"
    stockbit_score      = Column(Float, nullable=True)     # raw Stockbit scorer output (0-20)
    number_broker_buysell = Column(Integer, nullable=True) # Stockbit: more buyers = positive

    # ── Price behaviour ───────────────────────────────────────────────────────
    price_range_5d_pct  = Column(Float, nullable=True)  # (high5d - low5d) / close * 100
    volume_trend        = Column(String(20), nullable=True) # "rising" / "flat" / "falling"
    above_ma20          = Column(Boolean, default=False)
    atr_pct             = Column(Float, nullable=True)

    # ── Trade plan ────────────────────────────────────────────────────────────
    entry_price = Column(Float, nullable=True)
    stop_loss   = Column(Float, nullable=True)   # 7% below entry (wider — pre-breakout)
    target_1    = Column(Float, nullable=True)   # +15% first target
    target_2    = Column(Float, nullable=True)   # +25% second target

    # ── Breakout tracking (filled by tracker job after signal fires) ──────────
    has_broken_out   = Column(Boolean, default=False)
    breakout_date    = Column(Date, nullable=True)
    breakout_pct     = Column(Float, nullable=True)   # % gain from entry to breakout high

    stock = relationship("Stock", backref="prepump_signals")

    __table_args__ = (
        UniqueConstraint("stock_id", "signal_date", name="uq_prepump_stock_date"),
        Index("ix_prepump_date",       "signal_date"),
        Index("ix_prepump_stock_date", "stock_id", "signal_date"),
    )
