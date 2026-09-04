"""IDX market calendar — holiday list & market hours check."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

WIB = ZoneInfo("Asia/Jakarta")

# IDX official holidays 2026
IDX_HOLIDAYS_2026: set[date] = {
    date(2026, 1, 1),   # New Year's Day
    date(2026, 1, 27),  # Isra Mi'raj
    date(2026, 1, 29),  # Chinese New Year
    date(2026, 3, 28),  # Good Friday
    date(2026, 3, 31),  # Nyepi (Balinese New Year)
    date(2026, 5, 1),   # Labor Day
    date(2026, 5, 12),  # Waisak
    date(2026, 5, 29),  # Ascension Day
    date(2026, 6, 1),   # Pancasila Day
    date(2026, 6, 6),   # Eid Al-Fitr
    date(2026, 6, 9),   # Eid Al-Fitr Holiday
    date(2026, 8, 17),  # Independence Day
    date(2026, 9, 5),   # Eid Al-Adha (est.)
    date(2026, 9, 25),  # Islamic New Year (est.)
    date(2026, 11, 14), # Maulid Nabi (est.)
    date(2026, 12, 25), # Christmas
    date(2026, 12, 26), # Christmas Holiday
}

# Market session: 09:00–16:15 WIB (includes auction close)
MARKET_OPEN = time(9, 0)
MARKET_CLOSE = time(16, 15)


def is_market_open(dt: datetime | None = None) -> bool:
    """Return True if IDX market is currently open."""
    now = dt or datetime.now(WIB)
    # Ensure timezone-aware
    if now.tzinfo is None:
        now = now.replace(tzinfo=WIB)

    # Weekends: Monday=0 … Saturday=5, Sunday=6
    if now.weekday() >= 5:
        return False

    # Public holiday
    if now.date() in IDX_HOLIDAYS_2026:
        return False

    # Market hours
    return MARKET_OPEN <= now.time() <= MARKET_CLOSE


def is_trading_day(d: date | None = None) -> bool:
    """Return True if the given date is an IDX trading day (no hours check)."""
    d = d or datetime.now(WIB).date()
    if d.weekday() >= 5:
        return False
    return d not in IDX_HOLIDAYS_2026
