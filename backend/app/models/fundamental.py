from sqlalchemy import Column, Integer, Float, BigInteger, Date, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.database import Base


class FundamentalSnapshot(Base):
    __tablename__ = "fundamental_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)

    market_cap = Column(BigInteger, nullable=True)
    pbv = Column(Float, nullable=True)
    per = Column(Float, nullable=True)
    forward_pe = Column(Float, nullable=True)
    eps = Column(Float, nullable=True)
    book_value = Column(Float, nullable=True)
    dividend_yield = Column(Float, nullable=True)
    roe = Column(Float, nullable=True)
    roa = Column(Float, nullable=True)
    debt_to_equity = Column(Float, nullable=True)
    profit_margin = Column(Float, nullable=True)
    operating_margin = Column(Float, nullable=True)
    revenue_growth = Column(Float, nullable=True)
    earnings_growth = Column(Float, nullable=True)
    beta = Column(Float, nullable=True)
    free_float = Column(Float, nullable=True)

    piotroski_score = Column(Integer, nullable=True)
    piotroski_details = Column(Text, nullable=True)  # JSON string

    __table_args__ = (
        UniqueConstraint("stock_id", "date", name="uq_fund_stock_date"),
    )

    stock = relationship("Stock", back_populates="fundamentals")
