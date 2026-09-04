"""Seed database with stock data from Excel files."""
import re
import sys
from pathlib import Path
from datetime import datetime

import openpyxl
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.database import SessionLocal, engine, Base
from app.models.stock import Sector, Stock


SECTOR_MAP = {
    "Basic Materials": "basic-materials",
    "Consumer Cyclicals": "consumer-cyclicals",
    "Consumer Non-Cyclicals": "consumer-non-cyclicals",
    "Energy": "energy",
    "Financials": "financials",
    "Healthcare": "healthcare",
    "Industrials": "industrials",
    "Infrastructures": "infrastructures",
    "Properties & Real Estate": "properties-real-estate",
    "Technology": "technology",
    "Transportation & Logistic": "transportation-logistic",
}


def parse_shares(value: str | int | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    cleaned = str(value).replace(".", "").replace(",", "").strip()
    try:
        return int(cleaned)
    except ValueError:
        return None


def parse_listing_date(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    value = value.strip()
    for fmt in ("%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def extract_sector_name(filename: str) -> str | None:
    match = re.search(r"Daftar Saham\s+-\s+(.+?)\s+-\s+\d{8}", filename)
    if match:
        return match.group(1).strip()
    return None


def seed_from_excel(data_dir: str):
    data_path = Path(data_dir)
    xlsx_files = sorted(data_path.glob("Daftar Saham*.xlsx"))

    if not xlsx_files:
        print(f"No Excel files found in {data_path}")
        return

    db: Session = SessionLocal()
    try:
        total_stocks = 0

        for xlsx_file in xlsx_files:
            sector_name = extract_sector_name(xlsx_file.name)
            if not sector_name:
                print(f"  Skipping {xlsx_file.name} - cannot extract sector name")
                continue

            slug = SECTOR_MAP.get(sector_name, sector_name.lower().replace(" & ", "-").replace(" ", "-"))

            sector = db.query(Sector).filter(Sector.name == sector_name).first()
            if not sector:
                sector = Sector(name=sector_name, slug=slug, stock_count=0)
                db.add(sector)
                db.flush()

            wb = openpyxl.load_workbook(xlsx_file, read_only=True)
            ws = wb.active
            rows = list(ws.iter_rows(min_row=2, values_only=True))
            wb.close()

            count = 0
            for row in rows:
                if len(row) < 3 or not row[1]:
                    continue

                ticker = str(row[1]).strip().upper()
                name = str(row[2]).strip() if row[2] else ticker
                listing_date = parse_listing_date(row[3]) if len(row) > 3 else None
                shares = parse_shares(row[4]) if len(row) > 4 else None
                board = str(row[5]).strip() if len(row) > 5 and row[5] else None

                existing = db.query(Stock).filter(Stock.ticker == ticker).first()
                if existing:
                    continue

                stock = Stock(
                    ticker=ticker,
                    yf_ticker=f"{ticker}.JK",
                    name=name,
                    sector_id=sector.id,
                    listing_date=listing_date,
                    shares_outstanding=shares,
                    board=board,
                    is_active=True,
                )
                db.add(stock)
                count += 1

            sector.stock_count = count
            total_stocks += count
            print(f"  {sector_name}: {count} stocks")

        db.commit()
        print(f"\nTotal: {total_stocks} stocks seeded across {len(xlsx_files)} sectors")

    except Exception as e:
        db.rollback()
        print(f"Error: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    data_dir = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent.parent.parent.parent / "data")
    print(f"Seeding from: {data_dir}")
    seed_from_excel(data_dir)
