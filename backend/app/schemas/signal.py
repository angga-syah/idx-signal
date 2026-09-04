from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel


class StrategyDetailResponse(BaseModel):
    strategy_name: str
    category: str
    score: float
    max_score: float
    description: Optional[str] = None

    model_config = {"from_attributes": True}


class TrackingResponse(BaseModel):
    tracking_day: int
    target_date: date
    actual_date: Optional[date] = None
    close_price: Optional[float] = None
    high_since_signal: Optional[float] = None
    low_since_signal: Optional[float] = None
    price_change_pct: Optional[float] = None
    hit_target: bool = False
    hit_stop_loss: bool = False
    is_filled: bool = False

    model_config = {"from_attributes": True}


class SignalResponse(BaseModel):
    id: int
    stock_id: int
    ticker: str
    stock_name: str
    sector_name: str
    signal_date: date

    total_score: float
    technical_score: float
    fundamental_score: float

    risk_level: str
    market_cap_category: Optional[str] = None
    confidence: str

    entry_price: float
    stop_loss: float
    target_1: float
    target_2: Optional[float] = None
    risk_reward_ratio: Optional[float] = None

    close_price: float
    open_price: Optional[float] = None
    volume_on_date: Optional[int] = None
    avg_volume_20d: Optional[int] = None
    market_cap: Optional[int] = None
    market_cap_display: Optional[str] = None

    tracking_status: str = "active"
    final_result: Optional[str] = None

    strategy_details: list[StrategyDetailResponse] = []
    tracking: list[TrackingResponse] = []

    news_summary: Optional[str] = None
    news_sentiment: Optional[str] = None  # Positif / Negatif / Netral

    model_config = {"from_attributes": True}


class SignalListResponse(BaseModel):
    items: list[SignalResponse]
    total: int
    page: int
    per_page: int
    pages: int


class PerformanceResponse(BaseModel):
    strategy_name: str
    signal_count: int
    win_count: int
    loss_count: int
    neutral_count: int
    win_rate: float
    avg_return_pct: float


class DayPerf(BaseModel):
    day: int
    tracked: int
    win_rate: float
    avg_return: float
    best: float
    worst: float


class PerformanceSummary(BaseModel):
    total_signals: int
    completed_signals: int
    overall_win_rate: float
    avg_return_pct: float
    by_day: list[DayPerf] = []
    by_date: list[dict] = []
    by_strategy: list[PerformanceResponse] = []
    by_confidence: list[dict] = []
    by_risk_level: list[dict] = []
    by_sector: list[dict] = []
