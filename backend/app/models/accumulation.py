from sqlalchemy import (
    Column, Integer, Float, String, Boolean, Date,
    ForeignKey, DateTime, UniqueConstraint, Index,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class AccumulationSignal(Base):
    __tablename__ = "accumulation_signals"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    signal_date = Column(Date, nullable=False, index=True)
    generated_at = Column(DateTime, server_default=func.now())

    # Scoring
    total_score = Column(Float, nullable=False, default=0)
    confidence = Column(String(20), nullable=False)  # strong, moderate, watch

    # MA Convergence
    ma_spread_pct = Column(Float)        # max spread MA3/5/10/20 as % of close
    price_to_ma20_pct = Column(Float)    # (close - MA20) / MA20 * 100
    above_all_ma = Column(Boolean, default=False)  # close > MA20/50/100/200

    # Consolidation duration
    consecutive_days = Column(Integer, default=1)
    is_fresh = Column(Boolean, default=False)  # first time after being below MA20

    # Indicator strength (simplified II)
    macd_bullish = Column(Boolean, default=False)
    stoch_bullish = Column(Boolean, default=False)
    indicator_score = Column(Integer, default=0)  # 0-10

    # Volume & volatility
    volume_ratio = Column(Float)         # volume / volume_sma_20
    atr_pct = Column(Float)              # ATR14 / close * 100
    volume_divergence = Column(Boolean, default=False)  # vol up but price flat

    # Trade plan
    entry_price = Column(Float)    # close price
    stop_loss = Column(Float)      # below MA20
    target_1 = Column(Float)       # +20% or nearest resistance

    # Stockbit BandarDetector smart money data
    stockbit_score  = Column(Float,    nullable=True)   # 0-20 pts from Stockbit
    bandar_accdist  = Column(String(30), nullable=True) # "Acc" / "Strong Acc" / "Dist"

    # Cross-reference with other signal types
    also_eod = Column(Boolean, default=False)
    also_live = Column(Boolean, default=False)

    __table_args__ = (
        UniqueConstraint("stock_id", "signal_date", name="uq_acc_stock_date"),
        Index("ix_acc_date", "signal_date"),
        Index("ix_acc_stock_date", "stock_id", "signal_date"),
    )

    stock = relationship("Stock", backref="accumulation_signals")
    tracking = relationship("AccumulationTracking", back_populates="signal", cascade="all, delete-orphan")


class AccumulationTracking(Base):
    __tablename__ = "accumulation_tracking"

    id = Column(Integer, primary_key=True, index=True)
    signal_id = Column(Integer, ForeignKey("accumulation_signals.id", ondelete="CASCADE"), nullable=False, index=True)
    tracking_day = Column(Integer, nullable=False)   # 5, 10, 20, 30, 40, 50, 60, 70, 80, 90
    target_date = Column(Date, nullable=False)
    actual_date = Column(Date, nullable=True)
    close_price = Column(Float, nullable=True)
    high_since_signal = Column(Float, nullable=True)
    low_since_signal = Column(Float, nullable=True)
    price_change_pct = Column(Float, nullable=True)
    hit_target = Column(Boolean, default=False)
    hit_stop_loss = Column(Boolean, default=False)
    is_filled = Column(Boolean, default=False, index=True)

    __table_args__ = (
        UniqueConstraint("signal_id", "tracking_day", name="uq_acc_tracking_day"),
        Index("ix_acc_tracking_unfilled", "is_filled", "target_date"),
    )

    signal = relationship("AccumulationSignal", back_populates="tracking")
