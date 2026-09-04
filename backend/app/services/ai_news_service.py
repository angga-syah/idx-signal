"""Batch AI news generation for buy signals and accumulation signals."""
import logging
import time
import re
from datetime import date
from sqlalchemy.orm import Session

from app.models.signal import BuySignal
from app.models.accumulation import AccumulationSignal
from app.models.news_analysis import NewsAnalysis

logger = logging.getLogger(__name__)

_DELAY = 30.0  # seconds between Gemini calls — safe for 5 RPM free tier (2/min)
_MAX_PER_RUN = 55  # cap per nightly run — 3 keys × 20 RPD = 60 total, leave 5 buffer
_REUSE_DAYS = 1   # skip generation if stock already has news within this window


def _extract_sentiment(text: str) -> str | None:
    if "TIDAK ADA BERITA" in text.upper():
        return None
    # Look for "SENTIMEN FUNDAMENTAL:" line first
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("SENTIMEN FUNDAMENTAL:"):
            val = stripped[21:].strip().lower()
            if "positif" in val:
                return "Positif"
            if "negatif" in val:
                return "Negatif"
            return "Netral"
    # Fallback: scan full text
    text_lower = text.lower()
    if "positif" in text_lower:
        return "Positif"
    if "negatif" in text_lower:
        return "Negatif"
    return "Netral"


def _call_gemini(ticker: str, company_name: str, signal_date: date) -> dict | None:
    from app.config import settings
    if not settings.gemini_keys:
        logger.warning("No Gemini API key configured")
        return None
    try:
        from google.genai.types import Tool, GenerateContentConfig, GoogleSearch
        from app.services.gemini_client import call_gemini_with_rotation
    except ImportError:
        logger.error("google-genai not installed")
        return None

    from datetime import timedelta
    date_str = signal_date.strftime("%Y-%m-%d")
    start_date = (signal_date - timedelta(days=14)).strftime("%Y-%m-%d")
    prompt = (
        f"Cari berita fundamental terkini tentang saham {ticker} ({company_name}, IDX/BEI Indonesia).\n\n"
        f"RENTANG WAKTU YANG DICARI: {start_date} hingga {date_str} (14 hari terakhir).\n"
        f"PENTING: HANYA tampilkan berita yang dipublikasikan dalam rentang {start_date} s/d {date_str}.\n"
        f"ABAIKAN berita yang dipublikasikan sebelum {start_date}.\n\n"
        f"PRIORITASKAN sumber berikut (cari di sini terlebih dahulu):\n"
        f"- idx.co.id (keterbukaan informasi resmi BEI)\n"
        f"- investing.com/equities (berita saham IDX)\n"
        f"- kontan.co.id (berita keuangan & pasar modal Indonesia)\n"
        f"- bisnis.com/market (pasar modal)\n"
        f"- cnbcindonesia.com/market (pasar modal)\n"
        f"- idnfinancials.com (laporan keuangan IDX)\n"
        f"- stockbit.com (diskusi & berita saham)\n"
        f"- britama.com (profil & berita saham IDX)\n"
        f"- riset sekuritas: mandirisekuritas.co.id, miraeasset.co.id, bnisekuritas.co.id, "
        f"briinvestama.co.id, trimegahsekuritas.co.id, danareksa.com, "
        f"ipotstock.com (Indo Premier), phillip.co.id (Phillip Sekuritas), "
        f"panin.co.id (Panin Sekuritas), samuel.co.id, maybanksekuritas.co.id, "
        f"sinarmassekuritas.co.id, rhbtradesmart.co.id, cgsinternational.com, "
        f"sucorsekuritas.com, mncsekuritas.id\n\n"
        f"Tampilkan HANYA berita fundamental bisnis:\n"
        f"- Laporan keuangan (laba, pendapatan, margin)\n"
        f"- Aksi korporasi: dividen, rights issue, buyback, merger/akuisisi, obligasi\n"
        f"- Ekspansi/penutupan bisnis, kontrak baru, proyek baru\n"
        f"- Perubahan direksi/komisaris penting\n"
        f"- Isu regulasi, litigasi, sanksi BEI/OJK\n\n"
        f"JANGAN sertakan analisis pergerakan harga atau prediksi naik/turun saham.\n\n"
        f"Format jawaban:\n"
        f"BERITA:\n"
        f"• [YYYY-MM-DD] ringkasan berita 1 dalam 1 kalimat\n"
        f"• [YYYY-MM-DD] ringkasan berita 2 dalam 1 kalimat\n"
        f"(maksimal 4 poin, sertakan tanggal publikasi di tiap poin)\n\n"
        f"SENTIMEN FUNDAMENTAL: Positif / Negatif / Netral\n"
        f"ALASAN: [1 kalimat berdasarkan kondisi bisnis/keuangan saja]\n\n"
        f"Jika tidak ada berita fundamental dalam rentang {start_date} s/d {date_str}, balas hanya: TIDAK ADA BERITA\n"
        f"Gunakan Bahasa Indonesia."
    )

    try:
        response = call_gemini_with_rotation(
            model="gemini-2.5-flash",
            contents=prompt,
            config=GenerateContentConfig(
                tools=[Tool(google_search=GoogleSearch())],
                temperature=0.3,
            ),
        )
        text = ""
        sources = []
        if response.candidates:
            candidate = response.candidates[0]
            if candidate.content and candidate.content.parts:
                text = "".join(p.text for p in candidate.content.parts if hasattr(p, "text"))
            if hasattr(candidate, "grounding_metadata") and candidate.grounding_metadata:
                gm = candidate.grounding_metadata
                if hasattr(gm, "grounding_chunks") and gm.grounding_chunks:
                    for chunk in gm.grounding_chunks:
                        if hasattr(chunk, "web") and chunk.web:
                            sources.append({
                                "title": getattr(chunk.web, "title", ""),
                                "url": getattr(chunk.web, "uri", ""),
                            })
        summary = text.strip()
        sentiment = _extract_sentiment(summary)
        # If no news found, return None so caller skips DB write
        if "TIDAK ADA BERITA" in summary.upper() or not summary:
            logger.info(f"  {ticker}: no news found")
            return None
        return {
            "summary": summary,
            "sentiment": sentiment,
            "sources": sources[:5],
        }
    except Exception as e:
        err_str = str(e)
        if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
            logger.warning(f"Gemini quota exhausted for {ticker}: {e}")
            raise  # re-raise so the caller can abort
        logger.error(f"Gemini error for {ticker}: {e}")
        return None


def _upsert_news(db: Session, stock_id: int, signal_date: date, result: dict):
    existing = db.query(NewsAnalysis).filter(
        NewsAnalysis.stock_id == stock_id,
        NewsAnalysis.signal_date == signal_date,
    ).first()
    if existing:
        existing.summary = result["summary"]
        existing.sentiment = result["sentiment"]
        existing.sources = result["sources"]
    else:
        db.add(NewsAnalysis(
            stock_id=stock_id,
            signal_date=signal_date,
            summary=result["summary"],
            sentiment=result["sentiment"],
            sources=result["sources"],
        ))
    db.commit()


def generate_news_for_signals(db: Session, signal_date: date) -> tuple[int, list[str]]:
    """Generate AI news for all buy signals on signal_date. Skip if news already exists.
    Includes accumulation signals too (uses same ticker list, no duplicates).
    Returns (count_generated, errors).
    """
    # Collect unique stock_id -> (ticker, name) from both buy signals and accumulation signals
    from app.models.stock import Stock
    stocks_to_process: dict[int, tuple[str, str]] = {}

    buy_signals = db.query(BuySignal).filter(BuySignal.signal_date == signal_date).all()
    for s in buy_signals:
        stocks_to_process[s.stock_id] = (s.stock.ticker, s.stock.name)

    acc_signals = db.query(AccumulationSignal).filter(AccumulationSignal.signal_date == signal_date).all()
    for s in acc_signals:
        if s.stock_id not in stocks_to_process:
            stocks_to_process[s.stock_id] = (s.stock.ticker, s.stock.name)

    if not stocks_to_process:
        logger.info(f"No signals for {signal_date}, skipping AI news")
        return 0, []

    # Skip stocks that already have news within _REUSE_DAYS (saves quota for recurring signals)
    from datetime import timedelta
    cutoff = signal_date - timedelta(days=_REUSE_DAYS)
    recent_news_ids = {
        n.stock_id for n in db.query(NewsAnalysis.stock_id).filter(
            NewsAnalysis.signal_date >= cutoff,
            NewsAnalysis.signal_date <= signal_date,
        ).all()
    }
    to_generate = [(sid, ticker, name) for sid, (ticker, name) in stocks_to_process.items()
                   if sid not in recent_news_ids]
    skipped = len(stocks_to_process) - len(to_generate)
    if skipped:
        logger.info(f"Skipping {skipped} stocks with news in last {_REUSE_DAYS} days")

    # Prioritize: buy-signal stocks first, then accumulation-only
    buy_signal_ids = {s.stock_id for s in buy_signals}
    to_generate.sort(key=lambda x: (0 if x[0] in buy_signal_ids else 1))

    # Cap at _MAX_PER_RUN to stay within free tier daily quota
    if len(to_generate) > _MAX_PER_RUN:
        logger.info(f"Capping to {_MAX_PER_RUN} (total candidates: {len(to_generate)})")
        to_generate = to_generate[:_MAX_PER_RUN]

    logger.info(f"AI news for {signal_date}: {len(to_generate)} to generate, {skipped} skipped (delay={_DELAY}s)")

    generated = 0
    errors = []
    for i, (stock_id, ticker, name) in enumerate(to_generate):
        logger.info(f"  [{i+1}/{len(to_generate)}] {ticker}...")
        try:
            result = _call_gemini(ticker, name, signal_date)
        except Exception as e:
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e) or "quota" in str(e).lower():
                logger.error(f"Quota exhausted at {ticker} ({i+1}/{len(to_generate)}), stopping batch")
                errors.append(f"QUOTA_EXHAUSTED at {ticker}")
                break
            result = None
        if result is None:
            # None = no news found (expected) or non-quota API error — not a real error
            logger.info(f"    {ticker}: no news or skipped")
        else:
            try:
                _upsert_news(db, stock_id, signal_date, result)
                generated += 1
                logger.info(f"    {ticker}: {result['sentiment']}")
            except Exception as e:
                db.rollback()
                errors.append(f"{ticker}: DB error - {e}")

        if i < len(to_generate) - 1:
            time.sleep(_DELAY)

    logger.info(f"AI news done: {generated} generated, {len(errors)} errors")
    return generated, errors
