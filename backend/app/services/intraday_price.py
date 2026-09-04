from sqlalchemy import Column, Integer, Float, BigInteger, DateTime, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import relationship

from app.database import Base


class IntradayPrice(Base):
    """5-minute OHLCV data. Stored in UTC. Retained for 60 days (yfinance limit)."""
    __tablename__ = "intraday_prices"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False)
    datetime_utc = Column(DateTime(timezone=False), nullable=False)  # UTC naive
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(BigInteger, nullable=False)

    __table_args__ = (
        UniqueConstraint("stock_id", "datetime_utc", name="uq_intraday_stock_dt"),
        Index("ix_intraday_stock_dt", "stock_id", "datetime_utc"),
    )

    stock = relationship("Stock")
