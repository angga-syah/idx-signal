"""Management CLI for IDX Signal backend."""
import sys
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

from app.database import SessionLocal


def cmd_seed(data_dir=None):
    """Seed stocks from Excel files."""
    from app.workers.seed import seed_from_excel
    if not data_dir:
        data_dir = str(Path(__file__).parent.parent / "data" if (Path(__file__).parent.parent / "data").exists() else Path(__file__).parent.parent)
    seed_from_excel(data_dir)


def cmd_fetch_prices(period="1y", batch_size=None, delay=None):
    """Fetch price data for all stocks.
    Usage: python manage.py fetch-prices [period] [batch_size] [delay_seconds]
    Example (daily update): python manage.py fetch-prices 1y
    Example (full history):  python manage.py fetch-prices max 20 5
    """
    from app.services.data_fetcher import fetch_all_prices
    from app.config import settings
    if batch_size is not None:
        settings.YFINANCE_BATCH_SIZE = int(batch_size)
    if delay is not None:
        settings.YFINANCE_DELAY_SECONDS = float(delay)
    # For max period, use incremental=False to bypass last_price_date check
    # (fetch_batch_prices still skips dates already in DB row by row)
    incremental = (period != "max")
    print(f"Fetching prices: period={period}, batch={settings.YFINANCE_BATCH_SIZE}, delay={settings.YFINANCE_DELAY_SECONDS}s, incremental={incremental}")
    db = SessionLocal()
    try:
        total, errors = fetch_all_prices(db, period=period, incremental=incremental)
        print(f"Done. Rows: {total}, Errors: {len(errors)}")
    finally:
        db.close()


def cmd_fetch_fundamentals():
    """Fetch fundamental data for all stocks."""
    from app.services.data_fetcher import fetch_all_fundamentals
    db = SessionLocal()
    try:
        total, errors = fetch_all_fundamentals(db)
        print(f"Done. Fetched: {total}, Errors: {len(errors)}")
    finally:
        db.close()


def cmd_refresh_fundamentals(*tickers):
    """Re-fetch and overwrite fundamental data for specific tickers (or all if none given).
    Usage: python manage.py refresh-fundamentals TKIM BBCA ...
    """
    from datetime import date
    from app.services.data_fetcher import fetch_stock_fundamentals
    from app.models.stock import Stock
    db = SessionLocal()
    try:
        if tickers:
            stocks = db.query(Stock).filter(Stock.ticker.in_([t.upper() for t in tickers])).all()
        else:
            stocks = db.query(Stock).filter(Stock.is_active == True).all()
        today = date.today()
        ok = 0
        for s in stocks:
            result = fetch_stock_fundamentals(db, s, today, refresh=True)
            status = "OK" if result else "FAIL"
            print(f"  {s.ticker}: {status}")
            if result:
                ok += 1
        print(f"Done. Refreshed: {ok}/{len(stocks)}")
    finally:
        db.close()


def cmd_generate_signals(date_str=None):
    """Generate buy signals."""
    from datetime import date
    from app.services.signal_engine import generate_all_signals
    db = SessionLocal()
    try:
        signal_date = date.fromisoformat(date_str) if date_str else date.today()
        if signal_date.weekday() >= 5:
            print(f"Skipped: {signal_date} is a weekend ({signal_date.strftime('%A')})")
            return
        count, errors = generate_all_signals(db, signal_date)
        print(f"Done. Signals: {count}, Errors: {len(errors)}")
    finally:
        db.close()


def cmd_update_tracking():
    """Update signal tracking."""
    from app.services.signal_tracker import update_tracking
    db = SessionLocal()
    try:
        count = update_tracking(db)
        print(f"Done. Updated: {count}")
    finally:
        db.close()


def cmd_status():
    """Show system status."""
    from app.models.stock import Stock
    from app.models.price import DailyPrice
    from app.models.signal import BuySignal
    from sqlalchemy import func

    db = SessionLocal()
    try:
        total_stocks = db.query(Stock).count()
        active_stocks = db.query(Stock).filter(Stock.is_active == True).count()
        stocks_with_data = db.query(Stock).filter(Stock.last_price_date.isnot(None)).count()
        total_prices = db.query(DailyPrice).count()
        total_signals = db.query(BuySignal).count()
        latest_date = db.query(func.max(DailyPrice.date)).scalar()

        print(f"Stocks: {active_stocks}/{total_stocks} active")
        print(f"Stocks with price data: {stocks_with_data}")
        print(f"Total price records: {total_prices:,}")
        print(f"Total signals: {total_signals}")
        print(f"Latest price date: {latest_date}")
    finally:
        db.close()


def cmd_backtest(start_str=None, end_str=None):
    """Generate signals for a date range and track their performance."""
    from datetime import date, timedelta
    from app.models.price import DailyPrice
    from app.models.signal import BuySignal
    from app.services.signal_engine import generate_all_signals
    from app.services.signal_tracker import update_tracking
    from sqlalchemy import func, distinct

    db = SessionLocal()
    try:
        start = date.fromisoformat(start_str) if start_str else date(2026, 1, 2)
        end = date.fromisoformat(end_str) if end_str else date(2026, 2, 13)

        # Get all trading dates in range
        trading_dates = [
            row[0] for row in
            db.query(distinct(DailyPrice.date))
            .filter(DailyPrice.date >= start, DailyPrice.date <= end)
            .order_by(DailyPrice.date.asc())
            .all()
        ]

        print(f"Backtesting {len(trading_dates)} trading days from {start} to {end}")
        total_signals = 0

        for i, td in enumerate(trading_dates):
            # Skip if signals already exist for this date
            existing = db.query(BuySignal).filter(BuySignal.signal_date == td).count()
            if existing > 0:
                print(f"  {td}: {existing} signals already exist, skipping")
                total_signals += existing
                continue

            count, errors = generate_all_signals(db, signal_date=td)
            total_signals += count
            print(f"  {td}: {count} signals generated ({i+1}/{len(trading_dates)})")

        print(f"\nTotal signals: {total_signals}")

        # Update all tracking
        print("\nUpdating signal tracking...")
        updated = update_tracking(db, as_of_date=end)
        print(f"Tracking updated: {updated} entries")

        # Print performance summary
        completed = db.query(BuySignal).filter(BuySignal.tracking_status == "completed").all()
        active = db.query(BuySignal).filter(BuySignal.tracking_status == "active").all()

        # For active signals, check D+1 and D+3 performance
        from app.models.signal import SignalTracking
        d1_entries = (
            db.query(SignalTracking)
            .join(BuySignal)
            .filter(
                BuySignal.signal_date >= start,
                BuySignal.signal_date <= end,
                SignalTracking.tracking_day == 1,
                SignalTracking.is_filled == True,
            )
            .all()
        )
        d3_entries = (
            db.query(SignalTracking)
            .join(BuySignal)
            .filter(
                BuySignal.signal_date >= start,
                BuySignal.signal_date <= end,
                SignalTracking.tracking_day == 3,
                SignalTracking.is_filled == True,
            )
            .all()
        )
        d5_entries = (
            db.query(SignalTracking)
            .join(BuySignal)
            .filter(
                BuySignal.signal_date >= start,
                BuySignal.signal_date <= end,
                SignalTracking.tracking_day == 5,
                SignalTracking.is_filled == True,
            )
            .all()
        )
        d10_entries = (
            db.query(SignalTracking)
            .join(BuySignal)
            .filter(
                BuySignal.signal_date >= start,
                BuySignal.signal_date <= end,
                SignalTracking.tracking_day == 10,
                SignalTracking.is_filled == True,
            )
            .all()
        )

        print("\n=== BACKTEST RESULTS ===")
        print(f"Date range: {start} to {end}")
        print(f"Total signals generated: {total_signals}")

        for label, entries in [("D+1", d1_entries), ("D+3", d3_entries), ("D+5", d5_entries), ("D+10", d10_entries)]:
            if not entries:
                print(f"\n{label}: No data yet")
                continue
            wins = sum(1 for e in entries if e.price_change_pct and e.price_change_pct > 0)
            losses = sum(1 for e in entries if e.price_change_pct and e.price_change_pct < 0)
            avg_ret = sum(e.price_change_pct for e in entries if e.price_change_pct) / len(entries)
            max_ret = max(e.price_change_pct for e in entries if e.price_change_pct is not None)
            min_ret = min(e.price_change_pct for e in entries if e.price_change_pct is not None)
            targets_hit = sum(1 for e in entries if e.hit_target)
            sl_hit = sum(1 for e in entries if e.hit_stop_loss)
            wr = (wins / len(entries) * 100) if entries else 0

            print(f"\n{label} ({len(entries)} signals tracked):")
            print(f"  Win Rate: {wr:.1f}% ({wins}W / {losses}L)")
            print(f"  Avg Return: {avg_ret:+.2f}%")
            print(f"  Best: {max_ret:+.2f}% | Worst: {min_ret:+.2f}%")
            print(f"  Targets Hit: {targets_hit} | Stop Loss Hit: {sl_hit}")

    finally:
        db.close()


def cmd_fetch_foreign_flow(date_str=None):
    """Fetch net foreign flow from IDX for a specific date (default: yesterday).
    Usage: python manage.py fetch-foreign-flow [YYYY-MM-DD]
    """
    from datetime import date, timedelta
    from app.services.idx_fetcher import fetch_foreign_flow
    db = SessionLocal()
    try:
        target = date.fromisoformat(date_str) if date_str else date.today() - timedelta(days=1)
        print(f"Fetching foreign flow for {target}...")
        count, errors = fetch_foreign_flow(db, target)
        print(f"Done. Inserted: {count}, Errors: {len(errors)}")
        if errors:
            for e in errors[:5]:
                print(f"  Error: {e}")
    finally:
        db.close()


def cmd_backfill_foreign_flow(start_str=None, end_str=None):
    """Backfill net foreign flow from IDX for a date range.
    Usage: python manage.py backfill-foreign-flow [start_date] [end_date]
    Example: python manage.py backfill-foreign-flow 2025-07-01 2026-02-27
    """
    from datetime import date
    from app.services.idx_fetcher import fetch_foreign_flow_range
    db = SessionLocal()
    try:
        start = date.fromisoformat(start_str) if start_str else date(2025, 7, 1)
        end = date.fromisoformat(end_str) if end_str else date.today()
        print(f"Backfilling foreign flow from {start} to {end}...")
        total, errors = fetch_foreign_flow_range(db, start, end)
        print(f"Done. Total inserted: {total}, Errors: {len(errors)}")
    finally:
        db.close()


def cmd_fetch_intraday(date_str=None):
    """Fetch 5-min intraday OHLCV for all active stocks.
    Usage: python manage.py fetch-intraday [YYYY-MM-DD]
    Default: today
    """
    from datetime import date
    from app.services.intraday_fetcher import fetch_intraday_prices
    db = SessionLocal()
    try:
        target = date.fromisoformat(date_str) if date_str else date.today()
        print(f"Fetching 5-min intraday data for {target}...")
        count, errors = fetch_intraday_prices(db, target_date=target)
        print(f"Done. Rows inserted: {count}, Errors: {len(errors)}")
        if errors:
            for e in errors[:5]:
                print(f"  Error: {e}")
    finally:
        db.close()


def cmd_generate_accumulation(date_str=None):
    """Generate accumulation signals (consolidation detection)."""
    from datetime import date
    from app.services.accumulation_engine import generate_accumulation_signals
    db = SessionLocal()
    try:
        signal_date = date.fromisoformat(date_str) if date_str else date.today()
        if signal_date.weekday() >= 5:
            print(f"Skipped: {signal_date} is a weekend ({signal_date.strftime('%A')})")
            return
        count, errors = generate_accumulation_signals(db, signal_date)
        print(f"Done. Accumulation signals: {count}, Errors: {errors}")
    finally:
        db.close()


def cmd_generate_ai_news(date_str=None):
    """Generate AI news for buy+accumulation signals on given date.
    Usage: python manage.py generate-ai-news [YYYY-MM-DD]
    """
    from datetime import date
    from app.services.ai_news_service import generate_news_for_signals
    db = SessionLocal()
    try:
        signal_date = date.fromisoformat(date_str) if date_str else date.today()
        print(f"Generating AI news for {signal_date}...")
        count, errors = generate_news_for_signals(db, signal_date)
        print(f"Done. Generated: {count}, Errors: {len(errors)}")
        for e in errors[:5]:
            print(f"  Error: {e}")
    finally:
        db.close()


def cmd_generate_market_news(date_str=None):
    """Generate AI market brief (IHSG, global, macro) for a given date.
    Usage: python manage.py generate-market-news [YYYY-MM-DD]
    Default: today
    """
    from datetime import date
    from app.services.market_news_service import generate_market_news
    db = SessionLocal()
    try:
        target = date.fromisoformat(date_str) if date_str else date.today()
        print(f"Generating market news for {target}...")
        result = generate_market_news(db, target)
        if result:
            print(f"Done. Sentiment: {result['sentiment']}")
            print(f"Summary preview:\n{result['summary'][:300]}...")
        else:
            print("Failed — check logs for details.")
    finally:
        db.close()


def cmd_fetch_ca(_=None):
    """Fetch all corporate actions from IDX + yfinance, store to DB.
    Usage: python manage.py fetch-ca
    """
    from app.services.idx_ca_fetcher import fetch_all_ca_to_db
    db = SessionLocal()
    try:
        print("Fetching corporate actions (IDX all caTypes + yfinance dividends)...")
        count, errors = fetch_all_ca_to_db(db)
        print(f"Done. Upserted: {count} events, Errors: {len(errors)}")
        for e in errors[:10]:
            print(f"  Error: {e}")
    finally:
        db.close()


def cmd_snapshot_idx(date_str=None):
    """Snapshot IDX TradingSummary to DB for a specific date (default: today).
    Usage: python manage.py snapshot-idx [YYYY-MM-DD]
    """
    from datetime import date
    from app.services.idx_snapshot_service import snapshot_idx_to_db
    db = SessionLocal()
    try:
        target = date.fromisoformat(date_str) if date_str else date.today()
        print(f"Snapshotting IDX data for {target}...")
        count, errors = snapshot_idx_to_db(db, target)
        print(f"Done. Upserted: {count} rows, Errors: {len(errors)}")
        for e in errors[:5]:
            print(f"  Error: {e}")
    finally:
        db.close()


def cmd_backfill_idx_snapshots(start_str=None, end_str=None):
    """Backfill IDX snapshots from start_date to end_date.
    Usage: python manage.py backfill-idx-snapshots [start_date] [end_date]
    Example: python manage.py backfill-idx-snapshots 2026-02-08 2026-03-09
    """
    from datetime import date
    from app.services.idx_snapshot_service import backfill_idx_snapshots
    db = SessionLocal()
    try:
        start = date.fromisoformat(start_str) if start_str else date(2026, 2, 8)
        end = date.fromisoformat(end_str) if end_str else date.today()
        print(f"Backfilling IDX snapshots from {start} to {end}...")
        total, errors = backfill_idx_snapshots(db, start, end)
        print(f"Done. Total rows: {total}, Errors: {len(errors)}")
        if errors:
            for e in errors[:10]:
                print(f"  Error: {e}")
    finally:
        db.close()


def _cmd_update_acc_tracking():
    """Fill unfilled AccumulationTracking rows up to today."""
    from app.services.accumulation_tracker import update_accumulation_tracking
    db = SessionLocal()
    try:
        count = update_accumulation_tracking(db)
        print(f"Done. Filled: {count} accumulation tracking rows")
    finally:
        db.close()


def _cmd_backfill_acc_tracking():
    """Create + fill all missing AccumulationTracking rows for existing signals."""
    from app.services.accumulation_tracker import backfill_accumulation_tracking
    db = SessionLocal()
    try:
        added, filled = backfill_accumulation_tracking(db)
        print(f"Done. Added: {added} rows, Filled: {filled} rows")
    finally:
        db.close()


def cmd_backfill_tracking_days():
    """Add missing tracking rows (D+20..D+90) for existing signals, then fill them.

    Usage: python manage.py backfill-tracking-days
    """
    from app.models.signal import BuySignal, SignalTracking
    from app.services.signal_engine import TRACKING_DAYS, nth_trading_day
    from app.services.signal_tracker import update_tracking

    db = SessionLocal()
    try:
        signals = db.query(BuySignal).all()
        print(f"Processing {len(signals)} signals for tracking days: {TRACKING_DAYS}")

        existing_q = db.query(SignalTracking.signal_id, SignalTracking.tracking_day).all()
        existing_set = set(existing_q)

        added = 0
        for sig in signals:
            for day in TRACKING_DAYS:
                if (sig.id, day) not in existing_set:
                    target = nth_trading_day(sig.signal_date, day)
                    db.add(SignalTracking(
                        signal_id=sig.id,
                        tracking_day=day,
                        target_date=target,
                    ))
                    added += 1

        db.commit()
        print(f"Added {added} missing tracking rows. Running update_tracking...")

        count = update_tracking(db)
        print(f"Done. Filled: {count} tracking rows")
    finally:
        db.close()


COMMANDS = {
    "seed": cmd_seed,
    "fetch-prices": cmd_fetch_prices,
    "fetch-fundamentals": cmd_fetch_fundamentals,
    "refresh-fundamentals": cmd_refresh_fundamentals,
    "fetch-foreign-flow": cmd_fetch_foreign_flow,
    "backfill-foreign-flow": cmd_backfill_foreign_flow,
    "fetch-ca": cmd_fetch_ca,
    "snapshot-idx": cmd_snapshot_idx,
    "backfill-idx-snapshots": cmd_backfill_idx_snapshots,
    "generate-signals": cmd_generate_signals,
    "fetch-intraday": cmd_fetch_intraday,
    "generate-accumulation": cmd_generate_accumulation,
    "update-accumulation-tracking": lambda: _cmd_update_acc_tracking(),
    "backfill-accumulation-tracking": lambda: _cmd_backfill_acc_tracking(),
    "generate-ai-news": cmd_generate_ai_news,
    "generate-market-news": cmd_generate_market_news,
    "update-tracking": cmd_update_tracking,
    "backfill-tracking-days": cmd_backfill_tracking_days,
    "backtest": cmd_backtest,
    "status": cmd_status,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(f"Usage: python manage.py <command> [args]")
        print(f"Commands: {', '.join(COMMANDS.keys())}")
        sys.exit(1)

    cmd = sys.argv[1]
    args = sys.argv[2:]
    COMMANDS[cmd](*args)
