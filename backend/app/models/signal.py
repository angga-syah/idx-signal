from sqlalchemy import (
    Column, Integer, Float, String, Boolean, Date, BigInteger,
    ForeignKey, DateTime, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class BuySignal(Base):
    __tablename__ = "buy_signals"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    signal_date = Column(Date, nullable=False, index=True)
    generated_at = Column(DateTime, server_default=func.now())

    # Scoring
    total_score = Column(Float, nullable=False)
    technical_score = Column(Float, nullable=False)
    fundamental_score = Column(Float, nullable=False)

    # Classification
    risk_level = Column(String(20), nullable=False)  # low, medium, high, very_high
    market_cap_category = Column(String(20), nullable=True)  # large, mid, small, micro
    confidence = Column(String(20), nullable=False)  # strong, moderate, weak

    # Premium tier: 26-year walk-forward backtest (2026-06-30) found this specific
    # combo — on TOP of the 50d-breakout+tight-consolidation hard gate every signal
    # already passes — has the highest durable win rate found (57.4% win5 vs ~50%
    # base, positive every market era 2000-2026): ATR<2%, 3-month momentum >10%,
    # volume ratio 1-3x. Independent of total_score (a moderate-score signal can
    # still be premium), so it's its own column rather than overloading `confidence`
    # (which existing frontend/Telegram filters already key off strong/moderate/weak).
    premium_tier = Column(Boolean, nullable=False, default=False)

    # Was this breakout preceded by a tight, above-all-MA consolidation in the
    # prior 5 days? 26-year backtest: raises base-tier win5 42.6% -> 48.3%
    # (redundant with premium_tier for already-premium signals, so this is
    # mainly a quality signal for the non-premium "base" tier). This is the
    # legitimate way Accumulation adds value — as breakout confirmation, NOT
    # as its own standalone buy trigger (pre-breakout entry has no edge).
    pre_breakout_consolidation = Column(Boolean, nullable=False, default=False)

    # Trade plan
    entry_price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    target_1 = Column(Float, nullable=False)
    target_2 = Column(Float, nullable=True)
    risk_reward_ratio = Column(Float, nullable=True)

    # Context
    close_price = Column(Float, nullable=False)
    open_price = Column(Float, nullable=True)
    volume_on_date = Column(BigInteger, nullable=True)
    avg_volume_20d = Column(BigInteger, nullable=True)
    market_cap = Column(BigInteger, nullable=True)

    # Tracking status
    tracking_status = Column(String(20), default="active")  # active, completed, expired
    final_result = Column(String(20), nullable=True)  # win, loss, neutral

    __table_args__ = (
        UniqueConstraint("stock_id", "signal_date", name="uq_signal_stock_date"),
    )

    stock = relationship("Stock", back_populates="signals")
    strategy_details = relationship(
        "SignalStrategyDetail", back_populates="signal", cascade="all, delete-orphan"
    )
    tracking = relationship(
        "SignalTracking", back_populates="signal", cascade="all, delete-orphan"
    )


class SignalStrategyDetail(Base):
    __tablename__ = "signal_strategy_details"

    id = Column(Integer, primary_key=True, index=True)
    signal_id = Column(Integer, ForeignKey("buy_signals.id", ondelete="CASCADE"), nullable=False, index=True)
    strategy_name = Column(String(50), nullable=False)
    category = Column(String(20), nullable=False)  # technical, fundamental
    score = Column(Float, nullable=False)
    max_score = Column(Float, nullable=False)
    description = Column(Text, nullable=True)
    parameters = Column(Text, nullable=True)  # JSON string

    signal = relationship("BuySignal", back_populates="strategy_details")


class SignalTracking(Base):
    __tablename__ = "signal_tracking"

    id = Column(Integer, primary_key=True, index=True)
    signal_id = Column(Integer, ForeignKey("buy_signals.id", ondelete="CASCADE"), nullable=False, index=True)
    tracking_day = Column(Integer, nullable=False)  # 1, 3, 5, 10, 30
    target_date = Column(Date, nullable=False)
    actual_date = Column(Date, nullable=True)
    close_price = Column(Float, nullable=True)
    high_since_signal = Column(Float, nullable=True)
    low_since_signal = Column(Float, nullable=True)
    price_change_pct = Column(Float, nullable=True)
    hit_target = Column(Boolean, default=False)
    hit_stop_loss = Column(Boolean, default=False)
    is_filled = Column(Boolean, default=False)

    __table_args__ = (
        UniqueConstraint("signal_id", "tracking_day", name="uq_signal_tracking_day"),
    )

    signal = relationship("BuySignal", back_populates="tracking")
