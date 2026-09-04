from sqlalchemy import Column, Integer, BigInteger, Float, String, Date, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import relationship

from app.database import Base


class BrokerFlow(Base):
    """Per-stock per-broker buy/sell data.

    Source: Stockbit Market Detector API (primary) or IDX GetBrokerSummary (fallback).
    One row = one broker × one side (buy/sell) × one stock × one date.

    Key fields:
      broker_type: "Asing" (foreign) | "Lokal" | "Pemerintah" (govt)
      side:        "buy" | "sell"
      net_lot:     positive for buy, negative for sell (net position)
    """
    __tablename__ = "broker_flows"

    id          = Column(Integer, primary_key=True, index=True)
    stock_id    = Column(Integer, ForeignKey("stocks.id"), nullable=False)
    ticker      = Column(String(10), nullable=False)
    date        = Column(Date, nullable=False)
    broker_code = Column(String(10), nullable=False)

    # Buy/sell side
    side        = Column(String(4),  nullable=False, default="buy")   # "buy" | "sell"

    # Volume / value
    net_lot     = Column(BigInteger, default=0)   # net lots (neg for sell)
    total_lot   = Column(BigInteger, default=0)   # gross volume (all lots traded)
    net_value   = Column(Float,      default=0)   # net IDR value (neg for sell)
    total_value = Column(Float,      default=0)   # gross IDR value

    # Extra detail
    avg_price   = Column(Float,      default=0)
    broker_type = Column(String(20), default="")  # "Asing" | "Lokal" | "Pemerintah"
    freq        = Column(Integer,    default=0)

    # Source tracking
    source      = Column(String(20), default="stockbit")  # "stockbit" | "idx"

    stock = relationship("Stock")

    __table_args__ = (
        UniqueConstraint(
            "stock_id", "date", "broker_code", "side",
            name="uq_broker_flow_stock_date_broker_side",
        ),
        Index("ix_broker_flow_stock_date",  "stock_id", "date"),
        Index("ix_broker_flow_date",        "date"),
        Index("ix_broker_flow_broker_date", "broker_code", "date"),
        Index("ix_broker_flow_ticker_date", "ticker", "date"),
    )
