"""Internal webhook endpoints — not exposed to public, protected by WEBHOOK_SECRET."""
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internal", tags=["internal"])

_TOKEN_FILE = Path("/app/data/stockbit_token.txt")


class TokenPayload(BaseModel):
    token: str


def _check_secret(x_webhook_secret: str | None):
    secret = settings.WEBHOOK_SECRET
    if not secret:
        raise HTTPException(status_code=503, detail="WEBHOOK_SECRET not configured")
    if x_webhook_secret != secret:
        raise HTTPException(status_code=401, detail="Unauthorized")


@router.post("/update-token")
def update_token(
    payload: TokenPayload,
    x_webhook_secret: str | None = Header(default=None),
):
    _check_secret(x_webhook_secret)

    token = payload.token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="token is empty")

    from app.services.stockbit_fetcher import set_token, _decode_jwt_exp

    exp = _decode_jwt_exp(token)
    if exp is not None and exp <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="token is already expired, rejected")

    if _TOKEN_FILE.exists():
        current_exp = _decode_jwt_exp(_TOKEN_FILE.read_text().strip())
        # Refuse to replace a currently-valid, longer-lived token with a stale/shorter one.
        if current_exp and current_exp > datetime.now(timezone.utc) and exp and exp <= current_exp:
            raise HTTPException(
                status_code=409,
                detail=f"rejected: new token expires {exp} which is not later than current token expiring {current_exp}",
            )

    try:
        set_token(token)
        os.environ["STOCKBIT_TOKEN"] = token

        _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        _TOKEN_FILE.write_text(token)

        exp_str = exp.strftime("%Y-%m-%d %H:%M UTC") if exp else "unknown"

        logger.info(f"Stockbit token updated via webhook, expires {exp_str}, len={len(token)}")
        return {"ok": True, "expires": exp_str, "length": len(token)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Webhook token update failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
