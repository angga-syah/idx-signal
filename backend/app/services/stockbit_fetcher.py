"""Stockbit Market Detector fetcher — per-stock broker buy/sell data.

Endpoint: https://exodus.stockbit.com/marketdetectors/{TICKER}
Auth: Bearer JWT, expires every 24 hours — auto-refreshes via login.

Data per call:
  broker_summary.brokers_buy[]  — top 25 net buyers (type: Asing/Lokal/Pemerintah)
  broker_summary.brokers_sell[] — top 25 net sellers
  bandar_detector               — accumulation/distribution summary

Rate limit: x-rate-limit-limit=10 per window.
Strategy: only fetch stocks that are in active signals (not all 800 stocks).
Delay: 2s between requests to stay well within rate limit.

Env vars required:
  STOCKBIT_USERNAME  — your Stockbit login username or email
  STOCKBIT_PASSWORD  — your Stockbit password
"""
import logging
import random
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings

logger = logging.getLogger(__name__)

EXODUS_BASE    = "https://exodus.stockbit.com"
API_BASE       = "https://api.stockbit.com"
MARKET_DETECTOR_URL = f"{EXODUS_BASE}/marketdetectors/{{ticker}}"

REQUEST_DELAY_MIN = 2.0   # min delay between requests (randomised, human-like)
REQUEST_DELAY_MAX = 4.5   # max delay — jitter prevents predictable fingerprint
REQUEST_DELAY     = 2.5   # legacy constant (kept for backfill_stockbit.py compat)
LOGIN_TIMEOUT  = 20
FETCH_TIMEOUT  = 30

# ── In-memory token cache ─────────────────────────────────────────────────────
_token_cache: dict = {
    "access_token": None,
    "expires_at":   None,   # datetime UTC
    "refresh_token": None,  # stored from login response, used to silently renew
    "login_failed_at": None,  # datetime UTC — throttle repeated login attempts
}
LOGIN_FAIL_COOLDOWN = 600   # 10 min cooldown after failed login

# Known Stockbit refresh endpoints (tried in order)
_REFRESH_ENDPOINTS = [
    f"{API_BASE}/v2.4/token/refresh",
    f"{EXODUS_BASE}/token/refresh",
    f"{API_BASE}/v2/token/refresh",
]
REFRESH_TOKEN_FILE = Path("/app/data/stockbit_refresh_token.txt")


def _is_token_valid() -> bool:
    token = _token_cache["access_token"]
    exp   = _token_cache["expires_at"]
    if not token or not exp:
        return False
    # Treat as expired 5 minutes before actual expiry (safety buffer)
    return datetime.now(timezone.utc) < (exp - timedelta(minutes=5))


def _decode_jwt_exp(token: str) -> Optional[datetime]:
    """Extract expiry from JWT payload without verifying signature."""
    try:
        import base64, json
        parts = token.split(".")
        if len(parts) < 2:
            return None
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        exp_ts = payload.get("exp")
        return datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else None
    except Exception:
        return None


def _login() -> Optional[str]:
    """Login to Stockbit and return Bearer token. Returns None on failure."""
    username = getattr(settings, "STOCKBIT_USERNAME", "")
    password = getattr(settings, "STOCKBIT_PASSWORD", "")
    if not username or not password:
        logger.error("STOCKBIT_USERNAME / STOCKBIT_PASSWORD not set in .env")
        return None

    # Try primary login endpoint, then fallback
    endpoints = [
        f"{API_BASE}/v2.4/user/login",
        f"{EXODUS_BASE}/user/login",
        f"{API_BASE}/v2/user/login",
    ]
    payload = {"username": username, "password": password}
    headers = {
        "Content-Type":  "application/json",
        "User-Agent":    "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Mobile Safari/537.36",
        "Referer":       "https://stockbit.com/",
        "Origin":        "https://stockbit.com",
    }

    for url in endpoints:
        try:
            with httpx.Client(timeout=LOGIN_TIMEOUT) as client:
                resp = client.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    # Check for API-level error in 200 response (Stockbit returns errors as 200)
                    if data.get("error") or data.get("errors"):
                        err_msg = data.get("message") or data.get("error") or "unknown"
                        logger.warning(f"Stockbit login {url}: API error — {err_msg}")
                        continue
                    # Try all known token field paths for Stockbit API variants
                    token = (
                        data.get("data", {}).get("access_token")
                        or data.get("data", {}).get("token")
                        or data.get("data", {}).get("jwt")
                        or data.get("data", {}).get("accessToken")
                        or data.get("access_token")
                        or data.get("token")
                        or data.get("jwt")
                    )
                    if token:
                        # Capture refresh_token if returned (for silent renewal)
                        refresh = (
                            data.get("data", {}).get("refresh_token")
                            or data.get("data", {}).get("refreshToken")
                            or data.get("refresh_token")
                            or data.get("refreshToken")
                        )
                        if refresh:
                            _token_cache["refresh_token"] = refresh
                            try:
                                REFRESH_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
                                REFRESH_TOKEN_FILE.write_text(refresh)
                            except Exception:
                                pass
                            logger.info("Stockbit refresh_token captured and saved")
                        logger.info(f"Stockbit login OK via {url}")
                        return token
                    # Log top-level keys so we can find the correct field
                    top_keys = list(data.keys())
                    nested = list(data.get("data", {}).keys()) if isinstance(data.get("data"), dict) else []
                    logger.warning(
                        f"Stockbit login {url} returned 200 but no token found. "
                        f"Top keys: {top_keys}, data keys: {nested}"
                    )
                elif resp.status_code == 404:
                    continue   # try next endpoint
                else:
                    logger.warning(f"Stockbit login failed ({url}): HTTP {resp.status_code}")
        except Exception as e:
            logger.warning(f"Stockbit login error ({url}): {e}")

    logger.error("All Stockbit login endpoints failed")
    return None


def _try_refresh() -> Optional[str]:
    """Try to get a new access token using eipoRefreshToken (silent renewal).

    Stockbit stores eipoToken (access, 24h) and eipoRefreshToken (long-lived)
    in localStorage. We replicate the browser's silent renewal here.
    Returns new access_token string or None on failure.
    """
    refresh = _token_cache.get("refresh_token")
    if not refresh and REFRESH_TOKEN_FILE.exists():
        refresh = REFRESH_TOKEN_FILE.read_text().strip() or None
    if not refresh:
        return None

    base_headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Mobile Safari/537.36",
        "Referer":    "https://stockbit.com/",
        "Origin":     "https://stockbit.com",
    }

    # Strategy 1: Bearer refresh_token in Authorization header (most common for JWT refresh)
    # Strategy 2: JSON body {"refresh_token": "..."}
    # Try multiple known Stockbit endpoints with both strategies
    attempts = [
        (url, strategy)
        for url in _REFRESH_ENDPOINTS
        for strategy in ("bearer", "body")
    ]

    for url, strategy in attempts:
        try:
            with httpx.Client(timeout=LOGIN_TIMEOUT) as client:
                if strategy == "bearer":
                    headers = {**base_headers, "Content-Type": "application/json",
                               "Authorization": f"Bearer {refresh}"}
                    resp = client.post(url, json={}, headers=headers)
                else:
                    headers = {**base_headers, "Content-Type": "application/json"}
                    resp = client.post(url, json={"refresh_token": refresh}, headers=headers)

                if resp.status_code in (404, 405):
                    continue
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("error") or data.get("errors"):
                        continue
                    token = (
                        data.get("data", {}).get("access_token")
                        or data.get("data", {}).get("token")
                        or data.get("data", {}).get("jwt")
                        or data.get("data", {}).get("accessToken")
                        or data.get("data", {}).get("eipoToken")
                        or data.get("access_token")
                        or data.get("token")
                        or data.get("jwt")
                        or data.get("eipoToken")
                    )
                    if token:
                        new_refresh = (
                            data.get("data", {}).get("refresh_token")
                            or data.get("data", {}).get("eipoRefreshToken")
                            or data.get("refresh_token")
                            or data.get("eipoRefreshToken")
                        )
                        if new_refresh:
                            _token_cache["refresh_token"] = new_refresh
                            try:
                                REFRESH_TOKEN_FILE.write_text(new_refresh)
                            except Exception:
                                pass
                        logger.info(f"Stockbit token silently refreshed via {url} [{strategy}]")
                        return token
                    # Log response keys to help debug if token field name is different
                    top = list(data.keys())
                    nested = list(data.get("data", {}).keys()) if isinstance(data.get("data"), dict) else []
                    logger.debug(f"Refresh {url} [{strategy}] 200 but no token. keys={top} data={nested}")
        except Exception as e:
            logger.debug(f"Stockbit refresh attempt failed ({url} [{strategy}]): {e}")

    logger.debug("Stockbit silent refresh failed — falling back to login")
    return None


def get_token() -> Optional[str]:
    """Return a valid Bearer token, auto-login if expired.

    Priority:
    1. STOCKBIT_TOKEN env var (pre-set token, bypasses login)
    2. Cached valid token
    3. Auto-login (subject to LOGIN_FAIL_COOLDOWN)
    """
    # Priority 1: env var token (allows bypassing login when IP is rate-limited)
    # Read directly from os.environ so it works even if Settings class hasn't declared the field
    import os
    from pathlib import Path
    env_token = os.environ.get("STOCKBIT_TOKEN", "") or getattr(settings, "STOCKBIT_TOKEN", "")

    # Skip env token if it's already expired (stale from container startup)
    if env_token:
        exp = _decode_jwt_exp(env_token)
        if exp and datetime.now(timezone.utc) >= exp:
            logger.debug("Stockbit: env STOCKBIT_TOKEN is expired, ignoring")
            env_token = ""

    # Token file written by Telegram bot script on host — takes priority over expired env token
    token_file = Path("/app/data/stockbit_token.txt")
    if token_file.exists():
        file_token = token_file.read_text().strip()
        if file_token:
            file_exp = _decode_jwt_exp(file_token)
            # Skip file token if also expired
            if file_exp and datetime.now(timezone.utc) >= file_exp:
                logger.debug("Stockbit: token file is also expired, ignoring")
            elif not env_token or (file_exp and _decode_jwt_exp(env_token) and file_exp > _decode_jwt_exp(env_token)):
                env_token = file_token

    if env_token:
        if not _is_token_valid() or _token_cache["access_token"] != env_token:
            set_token(env_token)
            logger.info("Stockbit: using STOCKBIT_TOKEN from env/file")
        return _token_cache["access_token"]

    if _is_token_valid():
        return _token_cache["access_token"]

    # Cooldown: don't retry login if we just failed
    failed_at = _token_cache.get("login_failed_at")
    if failed_at:
        elapsed = (datetime.now(timezone.utc) - failed_at).total_seconds()
        if elapsed < LOGIN_FAIL_COOLDOWN:
            logger.debug(
                "Stockbit login cooldown active (%.0fs remaining) — skipping",
                LOGIN_FAIL_COOLDOWN - elapsed,
            )
            return None

    logger.info("Stockbit token expired or missing — trying silent refresh first")
    token = _try_refresh() or _login()
    if token:
        _token_cache["access_token"]   = token
        _token_cache["expires_at"]     = _decode_jwt_exp(token) or (
            datetime.now(timezone.utc) + timedelta(hours=23)
        )
        _token_cache["login_failed_at"] = None
        logger.info(f"Stockbit token cached, expires {_token_cache['expires_at'].isoformat()}")
    else:
        # Mark failure time for cooldown
        _token_cache["login_failed_at"] = datetime.now(timezone.utc)
        logger.warning(
            "Stockbit login failed — will retry in %d minutes",
            LOGIN_FAIL_COOLDOWN // 60,
        )
    return token


def set_token(token: str) -> None:
    """Manually set token (e.g. from env var STOCKBIT_TOKEN on startup)."""
    _token_cache["access_token"] = token
    _token_cache["expires_at"]   = _decode_jwt_exp(token) or (
        datetime.now(timezone.utc) + timedelta(hours=23)
    )
    logger.info(f"Stockbit token set manually, expires {_token_cache['expires_at']}")


# ── Fetch market detector for one stock ──────────────────────────────────────
def fetch_market_detector(
    ticker: str,
    date_from: Optional[str] = None,
    date_to:   Optional[str] = None,
) -> Optional[dict]:
    """Fetch Stockbit market detector (broker flow + bandar detector) for one stock.

    Args:
        ticker:    IDX stock code (e.g. "BBRI")
        date_from: "YYYY-MM-DD" — defaults to today
        date_to:   "YYYY-MM-DD" — defaults to today

    Returns raw response dict or None on error.
    """
    token = get_token()
    if not token:
        logger.error("Cannot fetch Stockbit data — no valid token")
        return None

    today_str = date.today().strftime("%Y-%m-%d")
    params = {
        "transaction_type": "TRANSACTION_TYPE_NET",
        "market_board":     "MARKET_BOARD_REGULER",
        "investor_type":    "INVESTOR_TYPE_ALL",
        "limit":            25,
        "from":             date_from or today_str,
        "to":               date_to   or today_str,
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept":        "application/json",
        "Referer":       "https://stockbit.com/",
        "User-Agent":    "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Mobile Safari/537.36",
    }
    url = MARKET_DETECTOR_URL.format(ticker=ticker.upper())

    try:
        with httpx.Client(timeout=FETCH_TIMEOUT) as client:
            resp = client.get(url, params=params, headers=headers)
            if resp.status_code == 401:
                # Token expired — force re-login
                logger.warning("Stockbit 401 — forcing re-login")
                _token_cache["access_token"] = None
                token = get_token()
                if not token:
                    return None
                headers["Authorization"] = f"Bearer {token}"
                resp = client.get(url, params=params, headers=headers)

            if resp.status_code == 402:
                logger.debug(f"Stockbit 402 for {ticker} — premium/follow required")
                raise httpx.HTTPStatusError("402", request=resp.request, response=resp)
            resp.raise_for_status()
            data = resp.json()
            return data.get("data")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 402:
            raise   # propagate so caller can handle no_access
        logger.error(f"Stockbit fetch failed for {ticker}: {e}")
        return None
    except Exception as e:
        logger.error(f"Stockbit fetch failed for {ticker}: {e}")
        return None


# ── Batch fetch + store for signal stocks ────────────────────────────────────
def fetch_and_store_broker_data(
    db: Session,
    target_date: date,
    tickers: Optional[list[str]] = None,
    lookback_days: int = 0,
) -> tuple[int, int, list[str]]:
    """Fetch Stockbit broker data for signal stocks and store in DB.

    Fetches a rolling window of `lookback_days` days per stock in a SINGLE API
    call (range query). This gives multi-day broker flow history for streak
    detection without needing 5x the API calls.

    If tickers is None, auto-selects from today's signals + accumulation signals.
    Skips tickers whose data for target_date is already stored.

    Returns (rows_stored, tickers_stored, errors).
    """
    from app.models.broker_flow import BrokerFlow
    from app.models.bandar_detector import BandarDetector
    from app.models.stock import Stock

    # Auto-select tickers if not specified
    if tickers is None:
        tickers = _get_signal_tickers(db, target_date)

    if not tickers:
        logger.info(f"Stockbit broker fetch: no signal tickers for {target_date}")
        return 0, 0, []

    # Skip tickers whose target_date data is already stored
    existing = set(
        row[0] for row in
        db.query(BrokerFlow.ticker)
        .filter(BrokerFlow.date == target_date, BrokerFlow.source == "stockbit")
        .distinct()
        .all()
    )
    tickers_to_fetch = [t for t in tickers if t not in existing]

    if not tickers_to_fetch:
        logger.info(
            f"Stockbit broker data already complete for {target_date} ({len(existing)} tickers)"
        )
        return len(existing), len(existing), []

    logger.info(
        f"Stockbit broker fetch: {len(tickers_to_fetch)} tickers for {target_date} "
        f"(lookback={lookback_days}d)"
    )

    stocks_map = {s.ticker: s.id for s in db.query(Stock.ticker, Stock.id).all()}

    # Fetch range: from (target_date - lookback) to target_date
    from_date  = target_date - timedelta(days=lookback_days)
    date_from  = from_date.strftime("%Y-%m-%d")
    date_to    = target_date.strftime("%Y-%m-%d")

    stored = 0
    tickers_stored = 0   # distinct tickers that actually got real data — the honest
                         # "success" count. `stored` counts ROWS, and a 402/no_access
                         # ticker is silently skipped (not in `errors`), so callers
                         # computing success as (total - len(errors)) were counting
                         # paywalled tickers as successes (2026-07-22 finding: a
                         # "Berhasil: 959" run actually stored real data for only 1).
    errors: list[str] = []
    consecutive_errors = 0

    for i, ticker in enumerate(tickers_to_fetch):
        if ticker not in stocks_map:
            continue

        # Exponential backoff after consecutive errors (max 60s)
        if consecutive_errors >= 3:
            backoff = min(60, 5 * (2 ** (consecutive_errors - 3)))
            logger.warning("Stockbit: %d consecutive errors — backing off %ds", consecutive_errors, backoff)
            time.sleep(backoff)

        try:
            data = fetch_market_detector(ticker, date_from=date_from, date_to=date_to)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 402:
                # Premium/follow required for this ticker on this account —
                # not an error, just no access. Skip it, keep going, and
                # don't let it count toward the consecutive-error backoff
                # (pre-existing bug: this used to be unhandled and crashed
                # the entire ~959-ticker batch on the first 402 encountered).
                logger.debug(f"{ticker}: 402 no_access, skipping")
                continue
            errors.append(f"{ticker}: HTTP {e.response.status_code}")
            consecutive_errors += 1
            time.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))
            continue

        if not data:
            errors.append(f"{ticker}: no data")
            consecutive_errors += 1
            time.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))
            continue

        consecutive_errors = 0  # reset on success
        stock_id = stocks_map[ticker]
        bs = data.get("broker_summary", {})
        bd = data.get("bandar_detector", {})

        # --- Parse the date from the response (netbs_date = "YYYYMMDD") ---
        # The API returns aggregated data for the whole range, with netbs_date
        # set to the `from` date. We store the row under target_date (the
        # reference date we queried for) rather than netbs_date, so that the
        # UniqueConstraint (stock_id, date, broker_code, side) works correctly.
        # Note: when lookback_days=5, the row represents the 5-day aggregate.
        # For per-day granularity you would need 5 separate single-day calls.
        store_date = target_date

        # --- Build broker flow rows ---
        rows_to_add: list = []

        for entry in (bs.get("brokers_buy") or []):
            broker_code = (entry.get("netbs_broker_code") or "").strip().upper()
            if not broker_code:
                continue
            rows_to_add.append(BrokerFlow(
                stock_id    = stock_id,
                ticker      = ticker,
                date        = store_date,
                broker_code = broker_code,
                side        = "buy",
                net_lot     = int(float(entry.get("blot")  or 0)),
                total_lot   = int(float(entry.get("blotv") or 0)),
                net_value   = float(entry.get("bval")  or 0),
                total_value = float(entry.get("bvalv") or 0),
                avg_price   = float(entry.get("netbs_buy_avg_price") or 0),
                broker_type = (entry.get("type") or "").strip(),
                freq        = int(float(entry.get("freq") or 0)),
                source      = "stockbit",
            ))

        for entry in (bs.get("brokers_sell") or []):
            broker_code = (entry.get("netbs_broker_code") or "").strip().upper()
            if not broker_code:
                continue
            rows_to_add.append(BrokerFlow(
                stock_id    = stock_id,
                ticker      = ticker,
                date        = store_date,
                broker_code = broker_code,
                side        = "sell",
                net_lot     = int(float(entry.get("slot")  or 0)),   # already negative
                total_lot   = int(float(entry.get("slotv") or 0)),
                net_value   = float(entry.get("sval")  or 0),        # negative
                total_value = float(entry.get("svalv") or 0),
                avg_price   = float(entry.get("netbs_sell_avg_price") or 0),
                broker_type = (entry.get("type") or "").strip(),
                freq        = int(float(entry.get("freq") or 0)),
                source      = "stockbit",
            ))

        # --- Store / update bandar detector ---
        if bd:
            _upsert_bandar_detector(db, stock_id, ticker, store_date, bd)

        # --- Commit per ticker (fail-safe: one bad ticker doesn't lose others) ---
        try:
            for row in rows_to_add:
                db.merge(row)   # merge handles upsert via UniqueConstraint
            db.commit()
            stored += len(rows_to_add)
            if rows_to_add:
                tickers_stored += 1
            logger.debug(
                "Stockbit %s: %d broker rows | bandar=%s",
                ticker, len(rows_to_add), bd.get("broker_accdist", "-"),
            )
        except Exception as e:
            db.rollback()
            errors.append(f"{ticker}: DB error {e}")
            logger.warning(f"Stockbit store failed for {ticker}: {e}")

        # Random human-like delay between requests
        if i < len(tickers_to_fetch) - 1:
            time.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))

    no_access = len(tickers_to_fetch) - tickers_stored - len(errors)
    logger.info(
        f"Stockbit broker fetch done: {stored} rows / {tickers_stored} tickers stored, "
        f"{no_access} no_access (paywall), {len(errors)} errors for {target_date}"
    )
    return stored, tickers_stored, errors


def _upsert_bandar_detector(
    db: Session, stock_id: int, ticker: str, target_date: date, bd: dict
) -> None:
    from app.models.bandar_detector import BandarDetector
    existing = db.query(BandarDetector).filter(
        BandarDetector.stock_id == stock_id,
        BandarDetector.date == target_date,
    ).first()

    accdist   = bd.get("broker_accdist") or ""
    num_bs    = int(bd.get("number_broker_buysell") or 0)
    total_buy = int(bd.get("total_buyer") or 0)
    total_sel = int(bd.get("total_seller") or 0)
    avg_price = float(bd.get("average") or 0)

    if existing:
        existing.accdist              = accdist
        existing.number_broker_buysell= num_bs
        existing.total_buyer          = total_buy
        existing.total_seller         = total_sel
        existing.average_price        = avg_price
    else:
        db.add(BandarDetector(
            stock_id               = stock_id,
            ticker                 = ticker,
            date                   = target_date,
            accdist                = accdist,
            number_broker_buysell  = num_bs,
            total_buyer            = total_buy,
            total_seller           = total_sel,
            average_price          = avg_price,
        ))


def _get_signal_tickers(db: Session, target_date: date) -> list[str]:
    """Get tickers to fetch broker flow for.

    If STOCKBIT_FETCH_ALL_STOCKS=true, returns all active stocks (~958).
    Otherwise, returns only stocks with signals in the last 30 days.
    """
    from app.config import settings
    from app.models.stock import Stock as _Stock

    if settings.STOCKBIT_FETCH_ALL_STOCKS:
        rows = db.query(_Stock.ticker).filter(_Stock.is_active == True).order_by(_Stock.ticker).all()
        return [r[0] for r in rows]

    return get_active_tickers_all_signals(db, as_of=target_date, days_back=30)


def get_active_tickers_all_signals(
    db: Session,
    as_of: Optional[date] = None,
    days_back: int = 90,
) -> list[str]:
    """Return unique tickers that appeared in any signal within the last days_back days.

    Covers all 4 signal types: BuySignal, AccumulationSignal, LiveSignalLog, PrepumpSignal.
    Used by daily fetcher and daily backfill to determine which stocks to score.
    """
    from app.models.signal import BuySignal
    from app.models.accumulation import AccumulationSignal
    from app.models.live_signal import LiveSignalLog
    from app.models.stock import Stock

    ref = as_of or date.today()
    cutoff_date = ref - timedelta(days=days_back)
    cutoff_dt   = datetime.combine(cutoff_date, datetime.min.time())

    tickers: set[str] = set()

    # Buy signals
    rows = (
        db.query(Stock.ticker)
        .join(BuySignal, BuySignal.stock_id == Stock.id)
        .filter(BuySignal.signal_date >= cutoff_date)
        .distinct().all()
    )
    tickers.update(r[0] for r in rows)

    # Accumulation signals
    rows = (
        db.query(Stock.ticker)
        .join(AccumulationSignal, AccumulationSignal.stock_id == Stock.id)
        .filter(AccumulationSignal.signal_date >= cutoff_date)
        .distinct().all()
    )
    tickers.update(r[0] for r in rows)

    # Live signals
    rows = (
        db.query(LiveSignalLog.ticker)
        .filter(LiveSignalLog.scanned_at >= cutoff_dt)
        .distinct().all()
    )
    tickers.update(r[0] for r in rows)

    # Pre-pump signals
    try:
        from app.models.prepump_signal import PrepumpSignal
        rows = (
            db.query(Stock.ticker)
            .join(PrepumpSignal, PrepumpSignal.stock_id == Stock.id)
            .filter(PrepumpSignal.signal_date >= cutoff_date)
            .distinct().all()
        )
        tickers.update(r[0] for r in rows)
    except Exception:
        pass  # table may not exist yet

    result = sorted(tickers)
    logger.info(f"Active tickers (last {days_back}d as of {ref}): {len(result)} stocks")
    return result


# ── Scoring helper (called from live_fetcher / signal scoring) ────────────────
def score_broker_accumulation_stockbit(
    db: Session,
    stock_id: int,
    ticker: str,
    as_of_date: date,
    lookback_days: int = 5,
) -> tuple[float, str]:
    """Score broker accumulation using Stockbit data. Returns (score 0-20, reason).

    Scoring logic:
      BandarDetector:
        accdist == "Strong Acc" → +8 pts
        accdist == "Acc"        → +5 pts
        number_broker_buysell > 5  → +3 pts (many more buyers than sellers)
        number_broker_buysell > 0  → +1 pt

      BrokerFlow (Asing / Pemerintah buyers):
        Foreign (Asing) net buyers today → +4 pts
        Foreign net buy 2+ consecutive days → +6 pts
        Foreign net buy 3+ consecutive days → +9 pts
        Government (Pemerintah) also buying → +2 pts extra

    Returns (0, "no data") if no Stockbit data found.
    """
    from app.models.broker_flow import BrokerFlow
    from app.models.bandar_detector import BandarDetector

    cutoff = as_of_date - timedelta(days=lookback_days + 2)

    # --- BandarDetector score ---
    # Look up to 3 days back (data may arrive with 1-day delay)
    bd_row = (
        db.query(BandarDetector)
        .filter(
            BandarDetector.stock_id == stock_id,
            BandarDetector.date     >= as_of_date - timedelta(days=3),
            BandarDetector.date     <= as_of_date,
        )
        .order_by(BandarDetector.date.desc())
        .first()
    )

    bd_score = 0.0
    bd_reason = ""
    if bd_row:
        accdist = (bd_row.accdist or "").strip()
        accdist_lower = accdist.lower()

        if "strong acc" in accdist_lower:
            bd_score += 8
            bd_reason = f"Strong Acc (Stockbit)"
        elif "acc" in accdist_lower and "dist" not in accdist_lower:
            bd_score += 5
            bd_reason = f"Acc (Stockbit)"
        elif "dist" in accdist_lower:
            return 0.0, "Dist — skip"  # bandar distributing: hard zero

        nbs = bd_row.number_broker_buysell or 0
        if nbs > 5:
            bd_score += 3
            bd_reason += f" +{nbs} net buyers"
        elif nbs > 0:
            bd_score += 1

    # --- BrokerFlow: foreign & govt net position ---
    rows = (
        db.query(BrokerFlow)
        .filter(
            BrokerFlow.stock_id == stock_id,
            BrokerFlow.date     >= cutoff,
            BrokerFlow.date     <= as_of_date,
            BrokerFlow.source.in_(["stockbit", "stockbit_daily", "stockbit_backfill"]),
        )
        .order_by(BrokerFlow.date.desc())
        .all()
    )

    if not rows and bd_row is None:
        return 0.0, "no stockbit data"

    # Group by date → net_lot for Asing and Pemerintah
    from collections import defaultdict
    date_foreign: dict[date, int] = defaultdict(int)
    date_govt:    dict[date, int] = defaultdict(int)

    for r in rows:
        if r.broker_type == "Asing":
            date_foreign[r.date] += r.net_lot or 0
        elif r.broker_type == "Pemerintah":
            date_govt[r.date]    += r.net_lot or 0

    all_dates = sorted(
        set(date_foreign.keys()) | set(date_govt.keys()),
        reverse=True
    )
    all_dates = [d for d in all_dates if d <= as_of_date]

    # Consecutive foreign net-buy streak
    streak = 0
    for d in all_dates:
        if date_foreign.get(d, 0) > 0:
            streak += 1
        else:
            break

    if streak >= 3:
        flow_score = 9.0
        flow_reason = f"foreign net-buy {streak}d streak"
    elif streak == 2:
        flow_score = 6.0
        flow_reason = "foreign net-buy 2d"
    elif streak == 1:
        flow_score = 4.0
        flow_reason = "foreign buying today"
    else:
        flow_score = 0.0
        flow_reason = ""

    # Govt bonus
    govt_bonus = 0.0
    if all_dates and date_govt.get(all_dates[0], 0) > 0:
        govt_bonus = 2.0
        flow_reason += " + govt buying"

    total = min(bd_score + flow_score + govt_bonus, 20.0)
    reason = " | ".join(filter(None, [bd_reason, flow_reason])) or "no signal"

    return total, reason
