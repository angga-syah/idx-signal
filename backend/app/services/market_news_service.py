"""AI market brief generation using Gemini with Google Search grounding."""
import logging
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models.market_news import MarketNews

logger = logging.getLogger(__name__)

_MODEL = "gemini-2.5-flash"


def _build_prompt(news_date: date) -> str:
    date_str = news_date.strftime("%d %B %Y")
    return (
        f"Buat ringkasan kondisi pasar modal Indonesia ({date_str}) untuk investor ritel.\n"
        f"Cari dari sumber kredibel (Bloomberg, Reuters, Bisnis Indonesia, Kontan, CNBC Indonesia, "
        f"Investing.com, IDX, Bank Indonesia):\n\n"
        f"1. IHSG: closing, perubahan %, volume, sentimen\n"
        f"2. Asing: net buy/sell total hari ini (miliar IDR)\n"
        f"3. Pasar global: Dow Jones, Nasdaq, S&P500, Nikkei, Hang Seng (pergerakan)\n"
        f"4. Komoditas: minyak mentah, emas, nikel, batu bara, CPO (relevan ke emiten IDX)\n"
        f"5. Makro: kurs Rupiah/USD, kebijakan BI, data ekonomi penting\n"
        f"6. Sektor: sektor terkuat dan terlemah hari ini di BEI\n"
        f"7. Highlight: berita utama yang mempengaruhi pasar besok\n\n"
        f"Format output:\n"
        f"SENTIMEN: [Positif/Negatif/Netral]\n"
        f"RINGKASAN:\n"
        f"[ringkasan 3-5 paragraf dalam Bahasa Indonesia, faktual, berbasis data]\n\n"
        f"POIN PENTING:\n"
        f"• [bullet 1]\n"
        f"• [bullet 2]\n"
        f"• [bullet 3-5]\n"
    )


def _extract_sentiment(text: str) -> str:
    # Look for "SENTIMEN: Positif/Negatif/Netral" line first
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("SENTIMEN:"):
            val = stripped[9:].strip().lower()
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


def _last_trading_day(d: date) -> date:
    """Return d if it's Mon-Fri, otherwise walk back to last Friday."""
    from datetime import timedelta
    while d.weekday() >= 5:  # Sat=5, Sun=6
        d -= timedelta(days=1)
    return d


def generate_market_news(db: Session, news_date: date) -> dict | None:
    """Generate AI market brief for news_date and save to DB.
    If news_date is a weekend, uses the last trading day (Fri) instead.
    Returns result dict or None.
    """
    news_date = _last_trading_day(news_date)
    from app.config import settings
    if not settings.gemini_keys:
        logger.warning("No Gemini API key configured — skipping market news generation")
        return None

    try:
        from google.genai.types import Tool, GenerateContentConfig, GoogleSearch
        from app.services.gemini_client import call_gemini_with_rotation
    except ImportError:
        logger.error("google-genai not installed")
        return None

    prompt = _build_prompt(news_date)
    logger.info(f"Generating market news for {news_date}...")

    try:
        response = call_gemini_with_rotation(
            model=_MODEL,
            contents=prompt,
            config=GenerateContentConfig(
                tools=[Tool(google_search=GoogleSearch())],
                temperature=0.3,
            ),
        )
    except Exception as e:
        logger.error(f"Gemini call failed for market news {news_date}: {e}")
        return None

    # Parse response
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
    if not summary:
        logger.warning(f"Empty response from Gemini for market news {news_date}")
        return None

    sentiment = _extract_sentiment(summary)

    # Upsert to DB
    existing = db.query(MarketNews).filter(MarketNews.news_date == news_date).first()
    if existing:
        existing.summary = summary
        existing.sentiment = sentiment
        existing.sources = sources[:8]
        existing.model = _MODEL
        existing.generated_at = datetime.now()
    else:
        db.add(MarketNews(
            news_date=news_date,
            summary=summary,
            sentiment=sentiment,
            sources=sources[:8],
            model=_MODEL,
        ))
    db.commit()

    logger.info(f"Market news generated for {news_date}: {sentiment}")
    return {
        "news_date": news_date.isoformat(),
        "summary": summary,
        "sentiment": sentiment,
        "sources": sources[:8],
        "model": _MODEL,
    }
