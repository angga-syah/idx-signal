from sqlalchemy import Column, Integer, String, Float, BigInteger, Date, DateTime, Index, UniqueConstraint
from sqlalchemy.sql import func
from app.database import Base

class IdxDailySummary(Base):
    __tablename__ = "idx_daily_summary"

    id = Column(Integer, primary_key=True)
    date = Column(Date, nullable=False)
    ticker = Column(String(10), nullable=False)
    name = Column(String(200))
    previous = Column(Float)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    change = Column(Float)
    change_pct = Column(Float)
    volume = Column(BigInteger)       # shares
    nilai = Column(Float)             # IDR value
    frequency = Column(Integer)
    foreign_buy = Column(BigInteger)
    foreign_sell = Column(BigInteger)
    snapshot_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("date", "ticker", name="uq_idx_daily_date_ticker"),
        Index("ix_idx_daily_summary_date", "date"),
    )
