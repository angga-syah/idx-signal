from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, field_validator


class StockCreate(BaseModel):
    ticker: str
    name: str
    sector_id: int
    board: Optional[str] = "Pengembangan"
    shares_outstanding: Optional[int] = None

    @field_validator("ticker")
    @classmethod
    def ticker_upper(cls, v: str) -> str:
        return v.strip().upper()


class SectorResponse(BaseModel):
    id: int
    name: str
    slug: str
    stock_count: int

    model_config = {"from_attributes": True}


class StockResponse(BaseModel):
    id: int
    ticker: str
    yf_ticker: str
    name: str
    sector_id: int
    sector_name: Optional[str] = None
    listing_date: Optional[date] = None
    shares_outstanding: Optional[int] = None
    board: Optional[str] = None
    is_active: bool
    last_price_date: Optional[date] = None
    last_close: Optional[float] = None

    model_config = {"from_attributes": True}


class StockListResponse(BaseModel):
    items: list[StockResponse]
    total: int
    page: int
    per_page: int
    pages: int


class PriceResponse(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int

    model_config = {"from_attributes": True}


class FundamentalResponse(BaseModel):
    date: date
    market_cap: Optional[int] = None
    pbv: Optional[float] = None
    per: Optional[float] = None
    forward_pe: Optional[float] = None
    eps: Optional[float] = None
    book_value: Optional[float] = None
    dividend_yield: Optional[float] = None
    roe: Optional[float] = None
    roa: Optional[float] = None
    debt_to_equity: Optional[float] = None
    profit_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    beta: Optional[float] = None
    piotroski_score: Optional[int] = None

    model_config = {"from_attributes": True}
