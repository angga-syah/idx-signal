"""
backfill_accumulation.py
========================
Clear accumulation_signals for a date range and regenerate.

Usage:
    python backfill_accumulation.py                    # default: 2026-01-01
    python backfill_accumulation.py 2026-01-01 --yes   # skip confirmation
    python backfill_accumulation.py 2026-01-01 --dry-run
"""

import sys
import time
from datetime import date, datetime

DEFAULT_START = date(2026, 1, 1)


def get_start_date() -> date:
    for arg in sys.argv[1:]:
        if arg.startswith("20"):
            try:
                return datetime.strptime(arg, "%Y-%m-%d").date()
            except ValueError:
                pass
    return DEFAULT_START


def dry_run_mode() -> bool:
    return "--dry-run" in sys.argv


def yes_mode() -> bool:
    return "--yes" in sys.argv or "-y" in sys.argv


def main():
    from app.database import SessionLocal
    from sqlalchemy import text
    from app.services.accumulation_engine import generate_accumulation_signals
    from app.services.accumulation_tracker import update_accumulation_tracking

    start_date = get_start_date()
    dry_run    = dry_run_mode()
    auto_yes   = yes_mode()
    end_date   = date.today()

    print("=" * 60)
    print("  ACCUMULATION SIGNAL BACKFILL")
    print(f"  Start : {start_date}")
    print(f"  End   : {end_date}")
    print(f"  Mode  : {'DRY RUN (no changes)' if dry_run else 'LIVE'}")
    print("=" * 60)

    db = SessionLocal()

    try:
        existing = db.execute(text(
            f"SELECT COUNT(*) FROM accumulation_signals "
            f"WHERE signal_date >= '{start_date}' AND signal_date <= '{end_date}'"
        )).scalar()
        rng = db.execute(text(
            "SELECT MIN(signal_date), MAX(signal_date) FROM accumulation_signals"
        )).fetchone()
        print(f"\nExisting accumulation_signals in range: {existing:,}")
        if rng[0]:
            print(f"Full date range in DB            : {rng[0]} → {rng[1]}")

        if dry_run:
            rows = db.execute(text(
                f"SELECT DISTINCT date FROM daily_prices "
                f"WHERE date >= '{start_date}' AND date <= '{end_date}' ORDER BY date"
            )).fetchall()
            print(f"\n[DRY RUN] Would process {len(rows)} trading dates.")
            return

        print(f"\nWill DELETE {existing:,} accumulation_signals in range, then regenerate.")
        if auto_yes:
            print("Auto-confirmed via --yes flag.")
        else:
            confirm = input("Lanjut? (ketik YES): ").strip()
            if confirm != "YES":
                print("Dibatalkan.")
                return

        print("Deleting existing accumulation_signals in range...")
        db.execute(text(
            f"DELETE FROM accumulation_signals "
            f"WHERE signal_date >= '{start_date}' AND signal_date <= '{end_date}'"
        ))
        db.commit()
        print("  Done — accumulation_signals cleared.\n")

        # Collect trading dates
        rows = db.execute(text(
            f"SELECT DISTINCT date FROM daily_prices "
            f"WHERE date >= '{start_date}' AND date <= '{end_date}' ORDER BY date"
        )).fetchall()
        trading_dates = [r[0] for r in rows]
        print(f"Trading dates to process: {len(trading_dates)}")

        t0      = time.time()
        total   = len(trading_dates)
        success = 0
        errors  = 0

        for i, sig_date in enumerate(trading_dates, 1):
            try:
                generate_accumulation_signals(db, signal_date=sig_date)
                success += 1
            except Exception as e:
                print(f"\n  ERROR {sig_date}: {e}")
                db.rollback()
                errors += 1
                continue

            elapsed   = time.time() - t0
            rate      = i / elapsed if elapsed > 0 else 1
            remaining = (total - i) / rate if rate > 0 else 0
            print(
                f"  [{i:>4}/{total}] {sig_date}  "
                f"elapsed {elapsed/60:.1f}m  "
                f"ETA {remaining/60:.1f}m",
                end="\r",
                flush=True,
            )

        print()

        # Run tracking after backfill
        print("\nRunning accumulation tracker...")
        try:
            n = update_accumulation_tracking(db)
            print(f"  Tracker updated {n} entries.")
        except Exception as e:
            print(f"  Tracker error: {e}")

        final = db.execute(text("SELECT COUNT(*) FROM accumulation_signals")).scalar()
        elapsed_total = (time.time() - t0) / 60
        print()
        print("=" * 60)
        print(f"  Done in {elapsed_total:.1f} minutes")
        print(f"  Dates processed : {success}/{total}")
        print(f"  Errors          : {errors}")
        print(f"  Total signals   : {final:,}")
        print("=" * 60)

    finally:
        db.close()


if __name__ == "__main__":
    main()
