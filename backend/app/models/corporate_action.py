"""Corporate action events model — stored in DB, fetched nightly from IDX."""
from sqlalchemy import BigInteger, Column, Date, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database import Base


class CorporateActionEvent(Base):
    __tablename__ = "corporate_action_events"

    id            = Column(Integer, primary_key=True)
    ticker        = Column(String(10), nullable=False)
    stock_id      = Column(Integer, ForeignKey("stocks.id"), nullable=True)
    event_date    = Column(Date, nullable=False)

    # IDX fields
    ca_type       = Column(String(60), nullable=False)   # "Dividen Saham", "Stock Split"
    ca_type_raw   = Column(String(50))                   # "dividenSaham", "stockSplit"
    source        = Column(String(20), default="idx")    # "idx" or "yfinance"
    color         = Column(String(20), default="gray")
    ratio         = Column(String(50), nullable=True)    # "1:5" for splits
    detail        = Column(String(500), nullable=True)   # e.g. "Diterbitkan: 100,000,000 saham"
    jumlah_saham  = Column(BigInteger, nullable=True)    # JumlahSaham from IDX
    jumlah_setelah= Column(BigInteger, nullable=True)    # JumlahSahamSetelahTindakan

    # yfinance cash dividend
    amount        = Column(Float, nullable=True)         # Rp per share (cash dividend)

    fetched_at    = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("ticker", "event_date", "ca_type_raw", name="uq_ca_ticker_date_type"),
        Index("ix_ca_ticker_date", "ticker", "event_date"),
        Index("ix_ca_stock_date", "stock_id", "event_date"),
        Index("ix_ca_event_date", "event_date"),
        Index("ix_ca_type_raw", "ca_type_raw"),
    )
