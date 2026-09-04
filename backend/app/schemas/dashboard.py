from datetime import date
from typing import Optional
from pydantic import BaseModel


class DashboardSummary(BaseModel):
    date: date
    total_signals: int
    strong_signals: int
    moderate_signals: int
    total_stocks: int
    stocks_with_data: int


class MoverResponse(BaseModel):
    rank: int
    ticker: str
    name: str
    sector_name: str
    open: float
    close: float
    high: float
    low: float
    change_pct: float
    volume: int
    nilai: Optional[float] = None       # actual IDR transaction value (from IDX)
    frequency: Optional[int] = None     # number of trades (from IDX)
    previous: Optional[float] = None    # previous close (from IDX)
    source: Optional[str] = None        # "idx" | "db"
    market_cap: Optional[int] = None
    market_cap_display: Optional[str] = None

    model_config = {"from_attributes": True}


class SectorHeatmapItem(BaseModel):
    sector_name: str
    sector_slug: str
    avg_change_pct: float
    stock_count: int
    advancers: int
    decliners: int
    top_gainer: Optional[str] = None
    top_gainer_pct: Optional[float] = None
    top_loser: Optional[str] = None
    top_loser_pct: Optional[float] = None
