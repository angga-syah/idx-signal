from sqlalchemy import Column, Integer, String, Text, Date, DateTime, JSON, Index
from sqlalchemy.sql import func

from app.database import Base


class MarketNews(Base):
    """AI-generated daily market brief (IHSG, global markets, macro)."""
    __tablename__ = "market_news"

    id = Column(Integer, primary_key=True)
    news_date = Column(Date, nullable=False, unique=True)
    generated_at = Column(DateTime(timezone=True), server_default=func.now())
    summary = Column(Text, nullable=True)
    sentiment = Column(String(20), nullable=True)  # Positif / Negatif / Netral
    sources = Column(JSON, nullable=True)
    model = Column(String(50), nullable=True)

    __table_args__ = (
        Index("ix_market_news_date", "news_date"),
    )
