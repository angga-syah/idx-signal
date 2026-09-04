from fastapi import APIRouter

from app.api.v1.stocks import router as stocks_router, sector_router
from app.api.v1.signals import router as signals_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.charts import router as charts_router
from app.api.v1.exports import router as exports_router
from app.api.v1.system import router as system_router
from app.api.v1.scanner import router as scanner_router
from app.api.v1.market import router as market_router
from app.api.v1.ai_news import router as ai_news_router
from app.api.v1.dividends import router as dividends_router
from app.api.v1.fundamentals import router as fundamentals_router
from app.api.v1.telegram import router as telegram_router
from app.api.v1.broker_flows import router as broker_flows_router
from app.api.v1.ara import router as ara_router
from app.api.v1.internal import router as internal_router
from app.api.v1.ai_recommendations import router as ai_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(sector_router)
api_router.include_router(stocks_router)
api_router.include_router(signals_router)
api_router.include_router(scanner_router)
api_router.include_router(dashboard_router)
api_router.include_router(charts_router)
api_router.include_router(exports_router)
api_router.include_router(system_router)
api_router.include_router(market_router)
api_router.include_router(ai_news_router)
api_router.include_router(dividends_router)
api_router.include_router(fundamentals_router)
api_router.include_router(telegram_router)
api_router.include_router(broker_flows_router)
api_router.include_router(ara_router)
api_router.include_router(internal_router)
api_router.include_router(ai_router)
