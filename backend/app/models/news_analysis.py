from sqlalchemy import Column, Integer, String, Date, DateTime, Text, ForeignKey, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class NewsAnalysis(Base):
    __tablename__ = "news_analysis"

    id = Column(Integer, primary_key=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False)
    signal_date = Column(Date, nullable=False)
    generated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    summary = Column(Text, nullable=True)
    sentiment = Column(String(20), nullable=True)  # Positif / Negatif / Netral
    sources = Column(JSON, nullable=True)

    stock = relationship("Stock", foreign_keys=[stock_id])

    __table_args__ = (
        UniqueConstraint("stock_id", "signal_date", name="uq_news_stock_date"),
        Index("ix_news_signal_date", "signal_date"),
    )
