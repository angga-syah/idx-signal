from sqlalchemy import Column, Integer, Float, BigInteger, Date, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import relationship

from app.database import Base


class ForeignFlow(Base):
    """Daily net foreign buy/sell per stock, sourced from IDX GetStockSummary."""
    __tablename__ = "foreign_flows"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False)
    date = Column(Date, nullable=False)

    foreign_buy = Column(BigInteger)    # shares bought by foreign investors
    foreign_sell = Column(BigInteger)   # shares sold by foreign investors
    net_foreign = Column(BigInteger)    # foreign_buy - foreign_sell (positive = net buy)

    # Extra context from the same endpoint
    volume = Column(BigInteger)         # total volume that day
    value = Column(Float)               # total value (IDR)
    frequency = Column(Integer)         # number of transactions

    stock = relationship("Stock")

    __table_args__ = (
        UniqueConstraint("stock_id", "date", name="uq_foreign_flow_stock_date"),
        Index("ix_foreign_flow_stock_date", "stock_id", "date"),
        Index("ix_foreign_flow_date", "date"),
    )
