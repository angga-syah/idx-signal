"""Fetch corporate action data from IDX — batch fetch all tickers, store in DB.

Confirmed fields (2026-02-28 test):
  KodeEmiten, TanggalPencatatan, JenisTindakan, JumlahSaham, JumlahSahamSetelahTindakan

Strategy:
  - Nightly batch: fetch each caType (ALL tickers, no kodeEmiten filter) → upsert to DB
  - Per-request: read from DB (fast, no HTTP)
  - yfinance cash dividends: also stored in DB with source="yfinance"
"""
import logging
import time
from datetime import date, timedelta
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# All valid caTypes from IDX (confirmed from DevTools + test)
_CA_TYPES = [
    "dividenSaham",
    "stockSplit",
    "hmetd",
    "tanpaHmetd",
    "esopMsop",
    "sahamBonus",
    "waran",
    "gabungUsaha",
    "reverseStock",
    "BuybackSaham",
    "PrivatePlacement",
    "konversiSaham",
]

_TYPE_LABEL: dict[str, str] = {
    "dividenSaham":    "Dividen Saham",
    "stockSplit":      "Stock Split",
    "hmetd":           "Rights Issue",
    "tanpaHmetd":      "Rights Issue (Tanpa HMETD)",
    "esopMsop":        "ESOP/MSOP",
    "sahamBonus":      "Saham Bonus",
    "waran":           "Waran",
    "gabungUsaha":     "Merger",
    "reverseStock":    "Reverse Stock",
    "BuybackSaham":    "Buyback",
    "PrivatePlacement":"Private Placement",
    "konversiSaham":   "Konversi Saham",
    "ipo":             "IPO",
    "partialDelisting":"Partial Delisting",
    "kurangModal":     "Kurang Modal",
    "companyListing":  "Company Listing",
}

CA_COLORS: dict[str, str] = {
    "Dividen Saham":              "teal",
    "Stock Split":                "orange",
    "Rights Issue":               "blue",
    "Rights Issue (Tanpa HMETD)": "cyan",
    "ESOP/MSOP":                  "purple",
    "Saham Bonus":                "green",
    "Waran":                      "yellow",
    "Merger":                     "pink",
    "Reverse Stock":              "red",
    "Buyback":                    "indigo",
    "Private Placement":          "violet",
    "Konversi Saham":             "gray",
    "IPO":                        "emerald",
    "Partial Delisting":          "red",
    "Kurang Modal":               "red",
    "Company Listing":            "emerald",
}


def _normalize_date(d: str) -> Optional[str]:
    if not d:
        return None
    d = d.strip()
    if len(d) == 10 and d[4] == "-":
        return d
    if "T" in d:
        return d.split("T")[0]
    if len(d) == 10 and d[2] == "/" and d[5] == "/":
        p = d.split("/")
        return f"{p[2]}-{p[1]}-{p[0]}"
    return d


def _calc_split_ratio(jumlah: float, jumlah_setelah: float) -> Optional[str]:
    """JumlahSaham = new shares issued (delta), JumlahSahamSetelahTindakan = total after.
    ratio = after / (after - issued) → e.g. BBCA: 123275050000/24655010000 = 5 → "1:5"
    """
    try:
        old = jumlah_setelah - jumlah
        if old <= 0:
            return None
        ratio = jumlah_setelah / old
        r = round(ratio)
        return f"1:{r}" if abs(ratio - r) < 0.05 else f"1:{ratio:.2f}"
    except Exception:
        return None


def _fetch_catype_all(ca_type: str, proxy_url: str, date_from: str = "") -> list[dict]:
    """Fetch ALL events for a caType (all tickers) from IDX via CF Worker.
    NOTE: IDX API ignores dateFrom/dateTo if non-empty — must use empty strings.
    """
    import urllib.request, json

    all_rows: list[dict] = []
    for start in range(0, 10000, 1000):
        # dateFrom/dateTo must be empty — IDX API doesn't support date filtering
        params = (
            f"path=ListingActivity/GetIssuedHistory"
            f"&caType={ca_type}"
            f"&dateFrom=&dateTo="
            f"&start={start}&length=1000"
        )
        url = f"{proxy_url.rstrip('/')}/?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read())
                rows = data.get("data", [])
                if not rows:
                    break
                all_rows.extend(rows)
                if len(all_rows) >= data.get("recordsTotal", 0):
                    break
        except Exception as e:
            logger.error(f"IDX CA fetch caType={ca_type} start={start}: {e}")
            break

    logger.info(f"IDX CA caType={ca_type}: fetched {len(all_rows)} rows")
    return all_rows


def _row_to_event(row: dict, ca_type: str, ticker_to_id: dict) -> Optional[dict]:
    """Convert raw IDX row to dict for DB upsert."""
    try:
        ticker = (row.get("KodeEmiten") or "").strip().upper()
        date_raw = row.get("TanggalPencatatan", "")
        date_str = _normalize_date(date_raw)
        if not ticker or not date_str:
            return None

        label = _TYPE_LABEL.get(ca_type, ca_type)
        color = CA_COLORS.get(label, "gray")
        jumlah = row.get("JumlahSaham") or 0
        jumlah_setelah = row.get("JumlahSahamSetelahTindakan") or 0

        ratio: Optional[str] = None
        detail: Optional[str] = None

        if label in ("Stock Split", "Reverse Stock"):
            ratio = _calc_split_ratio(float(jumlah), float(jumlah_setelah))
            if jumlah_setelah:
                detail = f"Total setelah: {int(jumlah_setelah):,}"

        elif label in ("Rights Issue", "Rights Issue (Tanpa HMETD)"):
            if jumlah:
                detail = f"Diterbitkan: {int(jumlah):,} saham"
            if jumlah_setelah:
                detail = (detail or "") + f" | Total: {int(jumlah_setelah):,}"

        elif label == "Dividen Saham":
            if jumlah:
                detail = f"Saham dividen: {int(jumlah):,}"

        elif label == "Saham Bonus":
            if jumlah and jumlah_setelah:
                old = jumlah_setelah - jumlah
                bonus_pct = round(jumlah / old * 100, 1) if old > 0 else 0
                detail = f"Saham bonus: {int(jumlah):,} ({bonus_pct}%)"

        elif label == "ESOP/MSOP":
            if jumlah:
                detail = f"Saham ESOP/MSOP: {int(jumlah):,}"

        elif label == "Waran":
            if jumlah:
                detail = f"Waran: {int(jumlah):,}"

        else:
            if jumlah:
                detail = f"Saham: {int(jumlah):,}"

        return {
            "ticker": ticker,
            "stock_id": ticker_to_id.get(ticker),
            "event_date": date_str,
            "ca_type": label,
            "ca_type_raw": ca_type,
            "source": "idx",
            "color": color,
            "ratio": ratio,
            "detail": detail,
            "jumlah_saham": int(jumlah) if jumlah else None,
            "jumlah_setelah": int(jumlah_setelah) if jumlah_setelah else None,
        }
    except Exception as e:
        logger.debug(f"Row parse error caType={ca_type}: {e}")
        return None


# ---------------------------------------------------------------------------
# Cross-database upsert helper
# ---------------------------------------------------------------------------

def _upsert_ca_batch(
    db: Session,
    model_class,
    rows: list[dict],
    update_keys: list[str],
    extra_set: dict | None = None,
):
    """Database-agnostic upsert on unique constraint (ticker, event_date, ca_type_raw).

    update_keys: column names to copy from the would-be-inserted row (excluded.*).
    extra_set:   additional {col: expression} overrides (e.g. fetched_at=func.now()).
    """
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as _insert
        stmt = _insert(model_class).values(rows)
        set_ = {k: getattr(stmt.excluded, k) for k in update_keys}
        if extra_set:
            set_.update(extra_set)
        stmt = stmt.on_conflict_do_update(constraint="uq_ca_ticker_date_type", set_=set_)
    else:
        # SQLite 3.24+ supports ON CONFLICT DO UPDATE via index_elements
        from sqlalchemy.dialects.sqlite import insert as _insert
        stmt = _insert(model_class).values(rows)
        set_ = {k: getattr(stmt.excluded, k) for k in update_keys}
        if extra_set:
            set_.update(extra_set)
        stmt = stmt.on_conflict_do_update(
            index_elements=["ticker", "event_date", "ca_type_raw"],
            set_=set_,
        )
    db.execute(stmt)


# ---------------------------------------------------------------------------
# BATCH FETCH — called nightly, stores to DB
# ---------------------------------------------------------------------------

def fetch_all_ca_to_db(db: Session) -> tuple[int, list]:
    """
    Batch fetch ALL corporate action events from IDX (all caTypes, all tickers).
    Fetch concurrently (12 caTypes in parallel), upsert to DB.
    Also fetches yfinance cash dividends for all stocks.
    Returns (total_upserted, errors).
    """
    from app.config import settings
    from app.models.corporate_action import CorporateActionEvent
    from app.models.stock import Stock

    proxy_url = getattr(settings, "IDX_PROXY_URL", None)
    if not proxy_url:
        logger.warning("IDX_PROXY_URL not configured")
        return 0, ["IDX_PROXY_URL not configured"]

    # Build ticker → stock_id map
    stocks = db.query(Stock.ticker, Stock.id).filter(Stock.is_active == True).all()
    ticker_to_id = {s.ticker: s.id for s in stocks}
    errors: list = []

    # Fetch all caTypes concurrently (IDX returns full history, ~2000 rows total)
    all_events: list[dict] = []

    def fetch_one(ca_type: str) -> list[dict]:
        rows = _fetch_catype_all(ca_type, proxy_url)
        return [e for r in rows if (e := _row_to_event(r, ca_type, ticker_to_id))]

    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = {executor.submit(fetch_one, ct): ct for ct in _CA_TYPES}
        for future in as_completed(futures):
            ct = futures[future]
            try:
                events = future.result()
                all_events.extend(events)
                logger.info(f"caType={ct}: {len(events)} events")
            except Exception as e:
                errors.append(f"caType={ct}: {e}")
                logger.error(f"IDX CA batch error caType={ct}: {e}")

    if not all_events:
        return 0, errors + ["No events fetched"]

    # Normalize all event dicts to same keys (required for bulk insert)
    _EVENT_KEYS = ["ticker", "stock_id", "event_date", "ca_type", "ca_type_raw",
                   "source", "color", "ratio", "detail",
                   "jumlah_saham", "jumlah_setelah", "amount"]
    normalized_raw = [{k: ev.get(k) for k in _EVENT_KEYS} for ev in all_events]

    # Deduplicate by (ticker, event_date, ca_type_raw) — IDX source data may have duplicates.
    # PostgreSQL ON CONFLICT DO UPDATE cannot handle multiple rows with the same conflict key
    # in a single INSERT statement, so we must deduplicate before inserting.
    seen: dict = {}
    for ev in normalized_raw:
        key = (ev["ticker"], ev["event_date"], ev["ca_type_raw"])
        seen[key] = ev  # last occurrence wins
    normalized = list(seen.values())
    logger.info(f"CA batch: {len(normalized_raw)} raw events → {len(normalized)} after dedup")

    # Upsert to DB (cross-database compatible)
    from sqlalchemy import func as sa_func
    _CA_UPDATE_KEYS = ["ca_type", "color", "ratio", "detail", "jumlah_saham", "jumlah_setelah", "stock_id", "amount"]
    upserted = 0
    batch_size = 500
    for i in range(0, len(normalized), batch_size):
        batch = normalized[i:i + batch_size]
        try:
            _upsert_ca_batch(db, CorporateActionEvent, batch,
                             update_keys=_CA_UPDATE_KEYS,
                             extra_set={"fetched_at": sa_func.now()})
            db.commit()
            upserted += len(batch)
        except Exception as e:
            db.rollback()
            errors.append(f"batch upsert error: {e}")
            logger.error(f"CA batch upsert error: {e}")

    # Also fetch yfinance cash dividends
    _fetch_yfinance_dividends_to_db(db, ticker_to_id, errors)

    logger.info(f"CA batch complete: {upserted} IDX events upserted, {len(errors)} errors")
    return upserted, errors


def _fetch_yfinance_dividends_to_db(db: Session, ticker_to_id: dict, errors: list):
    """Fetch cash dividends from yfinance for all active stocks, upsert to DB."""
    import yfinance as yf
    from app.models.corporate_action import CorporateActionEvent
    from app.models.stock import Stock

    stocks = db.query(Stock.ticker, Stock.yf_ticker).filter(Stock.is_active == True).all()
    events: list[dict] = []
    batch_size = 50

    for i in range(0, len(stocks), batch_size):
        batch = stocks[i:i + batch_size]
        tickers_str = " ".join(s.yf_ticker for s in batch)
        try:
            data = yf.download(tickers_str, period="3y", actions=True, auto_adjust=False, progress=False)
            div_data = data.get("Dividends") if isinstance(data, dict) else getattr(data, "Dividends", None)
            if div_data is None:
                continue
            for stock in batch:
                try:
                    col = div_data[stock.yf_ticker] if stock.yf_ticker in div_data.columns else None
                    if col is None:
                        continue
                    for dt, amount in col.dropna().items():
                        if float(amount) <= 0:
                            continue
                        events.append({
                            "ticker": stock.ticker,
                            "stock_id": ticker_to_id.get(stock.ticker),
                            "event_date": str(dt.date()),
                            "ca_type": "Dividen Tunai",
                            "ca_type_raw": "yfinance_dividend",
                            "source": "yfinance",
                            "color": "yellow",
                            "amount": round(float(amount), 4),
                        })
                except Exception:
                    pass
        except Exception as e:
            errors.append(f"yfinance dividend batch {i}: {e}")
            logger.warning(f"yfinance dividend fetch error batch {i}: {e}")

    if events:
        try:
            from sqlalchemy import func as sa_func
            _EVENT_KEYS = ["ticker", "stock_id", "event_date", "ca_type", "ca_type_raw",
                           "source", "color", "ratio", "detail",
                           "jumlah_saham", "jumlah_setelah", "amount"]
            normalized = [{k: ev.get(k) for k in _EVENT_KEYS} for ev in events]
            _upsert_ca_batch(db, CorporateActionEvent, normalized,
                             update_keys=["amount"],
                             extra_set={"fetched_at": sa_func.now()})
            db.commit()
            logger.info(f"yfinance dividends: {len(events)} events upserted")
        except Exception as e:
            db.rollback()
            errors.append(f"yfinance dividend upsert: {e}")
            logger.error(f"yfinance dividend upsert error: {e}")


# ---------------------------------------------------------------------------
# PER-TICKER READ — reads from DB (fast, no HTTP)
# ---------------------------------------------------------------------------

def get_idx_corporate_actions(ticker: str, db: Optional[Session] = None) -> list[dict]:
    """
    Get corporate actions for a ticker from DB.
    If db not provided, creates its own session (for backward compat).
    Returns newest-first list of CA events.
    """
    from app.models.corporate_action import CorporateActionEvent

    close_db = False
    if db is None:
        from app.database import SessionLocal
        db = SessionLocal()
        close_db = True

    try:
        rows = (
            db.query(CorporateActionEvent)
            .filter(CorporateActionEvent.ticker == ticker.upper())
            .order_by(CorporateActionEvent.event_date.desc())
            .all()
        )

        return [
            {
                "date": str(row.event_date),
                "type": row.ca_type,
                "type_raw": row.ca_type_raw or "",
                "color": row.color or "gray",
                "ratio": row.ratio,
                "detail": row.detail,
                "amount": row.amount,
                "jumlah_saham": row.jumlah_saham,
                "jumlah_setelah": row.jumlah_setelah,
                "source": row.source,
            }
            for row in rows
        ]
    finally:
        if close_db:
            db.close()
