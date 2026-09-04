"""
backfill_signals.py
===================
Clear all buy_signals and regenerate from START_DATE to today.

Usage:
    python backfill_signals.py                    # default: 2024-01-01
    python backfill_signals.py 2023-01-01         # custom start date
    python backfill_signals.py 2026-01-01 --dry-run  # preview only, no delete
"""

import sys
import time
from datetime import date, timedelta, datetime

# ─── CONFIG ─────────────────────────────────────────────────────────────────
DEFAULT_START = date(2024, 1, 1)
BATCH_COMMIT  = 1   # commit per tanggal (bukan per batch — untuk keamanan)
# ────────────────────────────────────────────────────────────────────────────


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
    from app.services.signal_engine import generate_all_signals

    start_date = get_start_date()
    dry_run    = dry_run_mode()
    auto_yes   = yes_mode()
    end_date   = date.today()

    print("=" * 60)
    print("  BUY SIGNAL BACKFILL")
    print(f"  Start : {start_date}")
    print(f"  End   : {end_date}")
    print(f"  Mode  : {'DRY RUN (no changes)' if dry_run else 'LIVE'}")
    print("=" * 60)

    db = SessionLocal()

    try:
        # ── Count existing signals ──────────────────────────────────────
        existing = db.execute(text("SELECT COUNT(*) FROM buy_signals")).scalar()
        rng      = db.execute(text("SELECT MIN(signal_date), MAX(signal_date) FROM buy_signals")).fetchone()
        print(f"\nExisting buy_signals: {existing:,}")
        if existing > 0:
            print(f"Date range          : {rng[0]} → {rng[1]}")

        if dry_run:
            print("\n[DRY RUN] Would DELETE all buy_signals then regenerate.")
            print("[DRY RUN] Counting trading dates...")
        else:
            # ── Confirm before delete ───────────────────────────────────
            print(f"\nWill DELETE all {existing:,} existing buy_signals.")
            if auto_yes:
                print("Auto-confirmed via --yes flag.")
            else:
                confirm = input("Lanjut? (ketik YES): ").strip()
                if confirm != "YES":
                    print("Dibatalkan.")
                    return

            print("Deleting existing buy_signals...")
            db.execute(text("TRUNCATE buy_signals CASCADE"))
            db.commit()
            print("  Done — buy_signals cleared.\n")

        # ── Collect all trading dates in range ──────────────────────────
        rows = db.execute(text(f"""
            SELECT DISTINCT date FROM daily_prices
            WHERE date >= '{start_date}' AND date <= '{end_date}'
            ORDER BY date
        """)).fetchall()
        trading_dates = [r[0] for r in rows]
        print(f"Trading dates to process: {len(trading_dates)}")

        if dry_run:
            print("[DRY RUN] Done — no changes made.")
            return

        # ── Generate signals per date ───────────────────────────────────
        t0      = time.time()
        total   = len(trading_dates)
        success = 0
        skipped = 0
        errors  = 0

        for i, sig_date in enumerate(trading_dates, 1):
            try:
                result = generate_all_signals(db, signal_date=sig_date)
                # generate_all_signals returns (count, errors) or just logs
                success += 1
            except Exception as e:
                print(f"  ERROR {sig_date}: {e}")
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
                end="\r"
            )

        print()

        # ── Final count ─────────────────────────────────────────────────
        final = db.execute(text("SELECT COUNT(*) FROM buy_signals")).scalar()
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
