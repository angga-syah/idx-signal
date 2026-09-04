from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./saham.db"

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    YFINANCE_BATCH_SIZE: int = 50
    YFINANCE_DELAY_SECONDS: float = 2.0
    YFINANCE_RETRY_COUNT: int = 3

    SIGNAL_SCORE_THRESHOLD: float = 40.0

    CORS_ORIGINS: str = "http://localhost:3000"

    EXCEL_DATA_DIR: str = "../data"

    SCHEDULER_ENABLED: bool = True
    TIMEZONE: str = "Asia/Jakarta"

    GEMINI_API_KEY: str = ""   # primary key (backward-compat)
    GEMINI_API_KEYS: str = ""  # additional keys, comma-separated
    IDX_PROXY_URL: str = ""  # Cloudflare Worker URL for IDX data (server IPs are blocked by Cloudflare)

    STOCKBIT_USERNAME: str = ""
    STOCKBIT_PASSWORD: str = ""
    STOCKBIT_TOKEN: str = ""  # Pre-set Bearer token (bypasses login; paste from browser DevTools)
    STOCKBIT_FETCH_ALL_STOCKS: bool = False  # If True, fetch all ~958 active stocks nightly (not just signal stocks)

    OPENROUTER_API_KEY: str = ""  # OpenRouter API key for ARA detector AI analysis
    WEBHOOK_SECRET: str = ""  # Secret for /api/v1/internal/* endpoints (bookmarklet auth)
    AI_ANALYSIS_ENABLED: bool = False  # Enable daily AI stock analysis at 04:00 WIB
    AI_ANALYSIS_MODEL: str = "openai/gpt-oss-120b:free"  # Primary model (free); fallback: google/gemini-2.5-pro

    @property
    def gemini_keys(self) -> list[str]:
        """Return all valid Gemini keys (deduplicated, primary key first)."""
        keys: list[str] = []
        if self.GEMINI_API_KEY:
            keys.append(self.GEMINI_API_KEY)
        if self.GEMINI_API_KEYS:
            for k in self.GEMINI_API_KEYS.split(","):
                k = k.strip()
                if k and k not in keys:
                    keys.append(k)
        return keys

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
