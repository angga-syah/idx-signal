"""Predict upcoming dividend ex-dates based on historical patterns."""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import text


def _day_of_year(d: date) -> int:
    return d.timetuple().tm_yday


def _date_from_day_of_year(year: int, doy: int) -> date:
    try:
        return date(year, 1, 1) + timedelta(days=doy - 1)
    except (ValueError, OverflowError):
        return date(year, 12, 31)


def _predict_for_stock(ticker: str, history: list[tuple[date, float]]) -> list[dict]:
    """Given sorted dividend history, return predicted upcoming dividends."""
    if len(history) < 2:
        return []

    today = date.today()
    current_year = today.year

    # Group by year
    by_year: dict[int, list[tuple[date, float]]] = defaultdict(list)
    for d, amt in sorted(history):
        by_year[d.year].append((d, amt))

    all_years = sorted(by_year.keys())
    # Only consider last 5 years for pattern detection
    recent_years = [y for y in all_years if y >= current_year - 5]
    if not recent_years:
        return []

    # Determine frequency: median dividends per year (exclude current year)
    past_years = [y for y in recent_years if y < current_year]
    if not past_years:
        return []

    counts = [len(by_year[y]) for y in past_years]
    freq = max(1, round(statistics.median(counts)))

    # Check if company stopped paying (skipped last 2 years)
    last_year = current_year - 1
    two_years_ago = current_year - 2
    paid_last_year = last_year in by_year and len(by_year[last_year]) > 0
    paid_two_ago = two_years_ago in by_year and len(by_year[two_years_ago]) > 0

    if not paid_last_year and not paid_two_ago:
        return []  # Likely stopped paying dividends

    results = []

    for slot_idx in range(freq):
        # Collect historical dates for this slot
        slot_data: list[tuple[date, float]] = []
        for year in past_years:
            divs = sorted(by_year.get(year, []))
            if len(divs) > slot_idx:
                slot_data.append(divs[slot_idx])

        if len(slot_data) < 1:
            continue

        slot_dates = [d for d, _ in slot_data]
        slot_amounts = [a for _, a in slot_data]

        # Average day-of-year for this slot
        days_of_year = [_day_of_year(d) for d in slot_dates]
        avg_doy = statistics.mean(days_of_year)
        std_days = statistics.stdev(days_of_year) if len(days_of_year) > 1 else 45

        # Predicted date for current year
        predicted = _date_from_day_of_year(current_year, int(round(avg_doy)))

        # If current year's slot is already confirmed, skip
        current_divs = sorted(by_year.get(current_year, []))
        if len(current_divs) > slot_idx:
            continue  # Already happened this year

        # If predicted date already passed by >60 days, predict next year
        if predicted < today - timedelta(days=60):
            predicted = _date_from_day_of_year(current_year + 1, int(round(avg_doy)))

        # Only show predictions within next 180 days
        days_until = (predicted - today).days
        if days_until < -30 or days_until > 180:
            continue

        # Estimated amount: last known × growth trend
        if len(slot_amounts) >= 2:
            growth = slot_amounts[-1] / slot_amounts[-2] if slot_amounts[-2] > 0 else 1.0
            growth = min(max(growth, 0.7), 1.5)  # cap: -30% to +50%
            estimated_amount = slot_amounts[-1] * growth
        else:
            estimated_amount = slot_amounts[-1]

        # Confidence scoring
        years_of_data = len(slot_data)
        if std_days <= 14 and years_of_data >= 3 and paid_last_year:
            confidence = "high"
        elif std_days <= 30 and years_of_data >= 2 and paid_last_year:
            confidence = "medium"
        else:
            confidence = "low"

        # Downgrade if skipped last year
        if not paid_last_year:
            confidence = "low"

        # Buy window: 4-8 weeks before predicted ex-date
        buy_window_start = predicted - timedelta(weeks=8)
        buy_window_end = predicted - timedelta(weeks=2)
        in_buy_window = buy_window_start <= today <= buy_window_end

        results.append({
            "ticker": ticker,
            "predicted_ex_date": predicted.isoformat(),
            "days_until": days_until,
            "estimated_amount": round(estimated_amount, 2),
            "last_amount": round(slot_amounts[-1], 2),
            "frequency_per_year": freq,
            "confidence": confidence,
            "std_days": round(std_days),
            "years_of_data": years_of_data,
            "in_buy_window": in_buy_window,
            "buy_window_start": buy_window_start.isoformat(),
            "buy_window_end": buy_window_end.isoformat(),
            "slot": slot_idx,
        })

    return results


def get_dividend_predictions(db: Session, days_ahead: int = 180, confidence_filter: Optional[str] = None) -> list[dict]:
    """Return predicted dividend ex-dates for all stocks with consistent history."""
    rows = db.execute(text("""
        SELECT s.ticker, ca.event_date, ca.amount
        FROM corporate_action_events ca
        JOIN stocks s ON s.ticker = ca.ticker
        WHERE ca.ca_type = 'Dividen Tunai'
          AND ca.amount IS NOT NULL
          AND ca.event_date IS NOT NULL
        ORDER BY ca.ticker, ca.event_date
    """)).fetchall()

    # Latest close price per ticker (DISTINCT ON is fast with index on stock_id, date)
    price_rows = db.execute(text("""
        SELECT s.ticker, p.close
        FROM (
            SELECT DISTINCT ON (stock_id) stock_id, close
            FROM daily_prices
            ORDER BY stock_id, date DESC
        ) p
        JOIN stocks s ON s.id = p.stock_id
    """)).fetchall()
    price_map = {r[0]: float(r[1]) for r in price_rows if r[1]}

    # Group by ticker
    history_by_ticker: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for ticker, event_date, amount in rows:
        history_by_ticker[ticker].append((event_date, float(amount)))

    predictions = []
    for ticker, history in history_by_ticker.items():
        preds = _predict_for_stock(ticker, history)
        last_close = price_map.get(ticker)
        for p in preds:
            # Annual yield = per-slot amount × freq / price
            total_annual = p["estimated_amount"] * p["frequency_per_year"]
            p["last_close"] = last_close
            p["div_yield"] = round(total_annual / last_close * 100, 2) if last_close else None
        predictions.extend(preds)

    # Apply filters
    today = date.today()
    cutoff = today + timedelta(days=days_ahead)
    predictions = [
        p for p in predictions
        if date.fromisoformat(p["predicted_ex_date"]) <= cutoff
    ]

    if confidence_filter:
        confidence_order = {"high": 3, "medium": 2, "low": 1}
        min_level = confidence_order.get(confidence_filter, 1)
        predictions = [p for p in predictions if confidence_order.get(p["confidence"], 0) >= min_level]

    # Sort: in_buy_window first, then by days_until
    predictions.sort(key=lambda x: (not x["in_buy_window"], x["days_until"]))

    return predictions
