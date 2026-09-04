from sqlalchemy import Column, Integer, String, Boolean, Date, BigInteger, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Sector(Base):
    __tablename__ = "sectors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    slug = Column(String(100), unique=True, nullable=False)
    stock_count = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())

    stocks = relationship("Stock", back_populates="sector")


class Stock(Base):
    __tablename__ = "stocks"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String(10), unique=True, nullable=False, index=True)
    yf_ticker = Column(String(15), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    sector_id = Column(Integer, ForeignKey("sectors.id"), nullable=False)
    listing_date = Column(Date, nullable=True)
    shares_outstanding = Column(BigInteger, nullable=True)
    board = Column(String(50), nullable=True)
    is_active = Column(Boolean, default=True)
    last_price_date = Column(Date, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    sector = relationship("Sector", back_populates="stocks")
    prices = relationship("DailyPrice", back_populates="stock", lazy="dynamic")
    fundamentals = relationship("FundamentalSnapshot", back_populates="stock", lazy="dynamic")
    signals = relationship("BuySignal", back_populates="stock", lazy="dynamic")
