from sqlalchemy import Column, Integer, Float, String, Date, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import relationship

from app.database import Base


class BandarDetector(Base):
    """Daily bandar/accumulation summary per stock from Stockbit Market Detector.

    One row per stock per date.

    Key fields:
      accdist: "Acc" | "Strong Acc" | "Dist" | "Strong Dist" | "Neutral"
      number_broker_buysell: positive = more buyers than sellers (bullish)
      total_buyer / total_seller: count of brokers on each side
    """
    __tablename__ = "bandar_detectors"

    id          = Column(Integer, primary_key=True, index=True)
    stock_id    = Column(Integer, ForeignKey("stocks.id"), nullable=False)
    ticker      = Column(String(10), nullable=False)
    date        = Column(Date, nullable=False)

    accdist                = Column(String(30), default="")   # "Acc" / "Dist" / etc
    number_broker_buysell  = Column(Integer, default=0)       # + = more buyers
    total_buyer            = Column(Integer, default=0)
    total_seller           = Column(Integer, default=0)
    average_price          = Column(Float,   default=0)

    stock = relationship("Stock")

    __table_args__ = (
        UniqueConstraint("stock_id", "date", name="uq_bandar_detector_stock_date"),
        Index("ix_bandar_detector_stock_date", "stock_id", "date"),
        Index("ix_bandar_detector_date",       "date"),
        Index("ix_bandar_detector_ticker_date","ticker", "date"),
    )
