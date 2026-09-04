from sqlalchemy import Boolean, Column, Date, DateTime, Float, Integer, String, Text
from sqlalchemy.sql import func

from app.database import Base


class AiDailyAnalysis(Base):
    """AI-generated daily stock analysis — one row per trading day."""
    __tablename__ = "ai_daily_analysis"

    id           = Column(Integer, primary_key=True, index=True)
    date         = Column(Date, nullable=False, unique=True, index=True)
    generated_at = Column(DateTime, server_default=func.now())
    model_used   = Column(String(100), nullable=True)

    # Candidates fed to AI
    candidates_count = Column(Integer, nullable=True)  # how many stocks sent
    prepump_count    = Column(Integer, nullable=True)
    ara_count        = Column(Integer, nullable=True)
    acc_count        = Column(Integer, nullable=True)

    # AI output (stored as JSON strings)
    market_view  = Column(Text, nullable=True)         # singkat kondisi pasar
    top_picks    = Column(Text, nullable=True)          # JSON array of picks
    watch_list   = Column(Text, nullable=True)          # JSON array
    avoid_list   = Column(Text, nullable=True)          # JSON array
    key_risks    = Column(Text, nullable=True)          # string
    confidence   = Column(String(20), nullable=True)   # TINGGI/SEDANG/RENDAH

    # Meta
    tokens_input  = Column(Integer, nullable=True)
    tokens_output = Column(Integer, nullable=True)
    cost_usd      = Column(Float, nullable=True)
    raw_response  = Column(Text, nullable=True)        # full AI response for debug
    error         = Column(Text, nullable=True)        # if generation failed
