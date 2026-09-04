"""AI Daily Stock Analyst — collects raw market data and asks AI to find best picks.

Candidates come from 3 signal tables (NOT based on scores):
  - prepump_signals  → asing_streak, bandar_accdist, volume_trend
  - ara_signals      → broksum_hhi, asing_streak, momentum
  - accumulation_signals → consecutive_days, volume_divergence, ma_spread

For each candidate, raw data is fetched (OHLCV, broker flow, foreign flow, fundamentals)
and sent to AI as a single prompt. AI decides the best picks independently.

Primary model : openai/gpt-oss-120b:free  (Finance #34, FREE, 131K ctx, reasoning)
Fallback model: google/gemini-2.5-pro     (thinking model, Finance #39, $1.83/mo)
"""
import json
import logging
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings

logger = logging.getLogger(__name__)

PRIMARY_MODEL  = "openai/gpt-oss-120b:free"
FALLBACK_MODEL = "google/gemini-2.5-pro"


# ── data collectors ────────────────────────────────────────────────────────────

def _get_candidates(db: Session, target_date: date) -> dict[str, dict]:
    """Collect all candidate tickers from the 3 signal tables."""
    from app.models.prepump_signal import PrepumpSignal
    from app.models.ara_signal import AraSignal
    from app.models.accumulation import AccumulationSignal
    from app.models.stock import Stock

    candidates: dict[str, dict] = {}

    def _stock_meta(stock_id: int) -> dict:
        s = db.query(Stock).filter(Stock.id == stock_id).first()
        return {"name": s.name if s else "?", "sector": s.sector.name if s and s.sector else "?"} if s else {}

    for p in db.query(PrepumpSignal).filter(PrepumpSignal.signal_date == target_date).all():
        s = db.query(Stock).filter(Stock.id == p.stock_id).first()
        if not s:
            continue
        tk = s.ticker
        if tk not in candidates:
            candidates[tk] = {"ticker": tk, "name": s.name,
                               "sector": s.sector.name if s.sector else "?",
                               "signals": [], "stock_id": p.stock_id}
        candidates[tk]["signals"].append("prepump")
        candidates[tk]["prepump"] = {
            "asing_streak":    p.asing_streak,
            "asing_net_value": p.asing_net_value,
            "bandar_accdist":  p.bandar_accdist,
            "stockbit_score":  p.stockbit_score,
            "volume_trend":    p.volume_trend,
            "price_range_5d":  p.price_range_5d_pct,
            "above_ma20":      p.above_ma20,
            "atr_pct":         p.atr_pct,
            "entry":           p.entry_price,
            "stop":            p.stop_loss,
            "target1":         p.target_1,
            "target2":         p.target_2,
        }

    for a in db.query(AraSignal).filter(AraSignal.scan_date == target_date).all():
        tk = a.ticker
        if tk not in candidates:
            s = db.query(Stock).filter(Stock.ticker == tk).first()
            candidates[tk] = {"ticker": tk,
                               "name": s.name if s else tk,
                               "sector": s.sector.name if s and s.sector else "?",
                               "signals": [], "stock_id": a.stock_id}
        candidates[tk]["signals"].append("ara")
        candidates[tk]["ara"] = {
            "confidence":         a.confidence,
            "asing_streak":       a.asing_streak,
            "volume_ratio":       a.volume_ratio,
            "consecutive_up":     a.consecutive_up_days,
            "broksum_hhi":        a.broksum_hhi,
            "pattern_a":          a.pattern_a_active,
            "broke_20d_high":     a.broke_20d_high,
            "pct_from_52w_high":  a.pct_from_52w_high,
            "close":              a.close,
            "gain_today":         a.today_gain_pct,
            "ara_price":          a.ara_price,
        }

    for ac in db.query(AccumulationSignal).filter(AccumulationSignal.signal_date == target_date).all():
        s = db.query(Stock).filter(Stock.id == ac.stock_id).first()
        if not s:
            continue
        tk = s.ticker
        if tk not in candidates:
            candidates[tk] = {"ticker": tk, "name": s.name,
                               "sector": s.sector.name if s.sector else "?",
                               "signals": [], "stock_id": ac.stock_id}
        candidates[tk]["signals"].append("acc")
        candidates[tk]["acc"] = {
            "consecutive_days":  ac.consecutive_days,
            "ma_spread_pct":     ac.ma_spread_pct,
            "above_all_ma":      ac.above_all_ma,
            "volume_divergence": ac.volume_divergence,
            "volume_ratio":      ac.volume_ratio,
            "atr_pct":           ac.atr_pct,
            "bandar_accdist":    ac.bandar_accdist,
            "stockbit_score":    ac.stockbit_score,
            "macd_bullish":      ac.macd_bullish,
            "is_fresh":          ac.is_fresh,
            "entry":             ac.entry_price,
            "stop":              ac.stop_loss,
            "target1":           ac.target_1,
        }

    return candidates


def _get_ohlcv(db: Session, stock_id: int, target_date: date, days: int = 20) -> list[dict]:
    from app.models.price import DailyPrice
    rows = (
        db.query(DailyPrice)
        .filter(DailyPrice.stock_id == stock_id, DailyPrice.date <= target_date)
        .order_by(DailyPrice.date.desc())
        .limit(days)
        .all()
    )
    return [{"date": str(r.date), "c": r.close, "v": r.volume} for r in reversed(rows)]


def _get_foreign_flow(db: Session, stock_id: int, target_date: date, days: int = 5) -> list[dict]:
    from app.models.foreign_flow import ForeignFlow
    since = target_date - timedelta(days=14)
    rows = (
        db.query(ForeignFlow)
        .filter(ForeignFlow.stock_id == stock_id,
                ForeignFlow.date >= since,
                ForeignFlow.date <= target_date)
        .order_by(ForeignFlow.date.desc())
        .limit(days)
        .all()
    )
    return [{"date": str(r.date), "net": r.net_foreign} for r in reversed(rows)]


def _get_broker_net(db: Session, ticker: str, target_date: date, days: int = 5) -> list[dict]:
    """Returns top net buyers/sellers (aggregated per broker per day)."""
    since = target_date - timedelta(days=14)
    sql = text("""
        SELECT broker_code, broker_type,
               SUM(net_value) AS total_net,
               SUM(total_value) AS total_val
        FROM broker_flows
        WHERE ticker = :tk AND date >= :since AND date <= :dt
        GROUP BY broker_code, broker_type
        ORDER BY ABS(SUM(net_value)) DESC
        LIMIT 8
    """)
    rows = db.execute(sql, {"tk": ticker, "since": since, "dt": target_date}).fetchall()
    return [{"broker": r.broker_code, "type": r.broker_type,
             "net_idr": round(r.total_net / 1e6, 1),   # juta IDR
             "vol_idr": round(r.total_val / 1e6, 1)} for r in rows]


def _get_fundamental(db: Session, stock_id: int) -> dict:
    from app.models.fundamental import FundamentalSnapshot
    f = (
        db.query(FundamentalSnapshot)
        .filter(FundamentalSnapshot.stock_id == stock_id)
        .order_by(FundamentalSnapshot.date.desc())
        .first()
    )
    if not f:
        return {}
    mktcap_t = round(f.market_cap / 1e12, 1) if f.market_cap else None
    return {
        "pe":    round(f.per, 1) if f.per else None,
        "pbv":   round(f.pbv, 1) if f.pbv else None,
        "roe":   round(f.roe * 100, 1) if f.roe else None,
        "mktcap_T": mktcap_t,
        "piotroski": f.piotroski_score,
    }


def _get_global_market() -> str:
    """Fetch latest global market data via yfinance."""
    try:
        import yfinance as yf
        tickers = {
            "S&P500":   "^GSPC",
            "Nikkei":   "^N225",
            "HangSeng": "^HSI",
            "DXY":      "DX-Y.NYB",
            "Gold":     "GC=F",
            "Oil(WTI)": "CL=F",
            "USD/IDR":  "USDIDR=X",
            "VIX":      "^VIX",
            "CPO":      "FCPO.KL",
        }
        parts = []
        data = yf.download(
            list(tickers.values()), period="2d", interval="1d",
            progress=False, auto_adjust=True, threads=True
        )
        closes = data["Close"] if "Close" in data else data.get("close", data)
        for label, sym in tickers.items():
            try:
                vals = closes[sym].dropna()
                if len(vals) >= 2:
                    prev, last = float(vals.iloc[-2]), float(vals.iloc[-1])
                    chg = (last - prev) / prev * 100
                    parts.append(f"{label}: {last:,.2f} ({chg:+.2f}%)")
                elif len(vals) == 1:
                    parts.append(f"{label}: {float(vals.iloc[-1]):,.2f}")
            except Exception:
                pass
        return " | ".join(parts) if parts else "Data global tidak tersedia."
    except Exception as e:
        logger.warning(f"Global market fetch failed: {e}")
        return "Data global tidak tersedia."


def _get_market_brief(db: Session, target_date: date) -> str:
    """Get AI-generated market brief from market_news table (generated at 01:45 WIB)."""
    from app.models.market_news import MarketNews
    from datetime import timedelta
    rec = (
        db.query(MarketNews)
        .filter(MarketNews.news_date >= target_date - timedelta(days=3),
                MarketNews.news_date <= target_date)
        .order_by(MarketNews.news_date.desc())
        .first()
    )
    if rec and rec.summary:
        return f"[{rec.news_date}] {rec.summary[:600]}"
    return ""


def _get_stock_news(db: Session, stock_id: int, target_date: date) -> str:
    """Get latest news summary for a stock from news_analysis table."""
    from app.models.news_analysis import NewsAnalysis
    from datetime import timedelta
    rec = (
        db.query(NewsAnalysis)
        .filter(NewsAnalysis.stock_id == stock_id,
                NewsAnalysis.signal_date >= target_date - timedelta(days=7),
                NewsAnalysis.signal_date <= target_date)
        .order_by(NewsAnalysis.signal_date.desc())
        .first()
    )
    if rec and rec.summary and "TIDAK ADA BERITA" not in (rec.summary or "").upper():
        sentiment_icon = {"Positif": "📈", "Negatif": "📉", "Netral": "➡️"}.get(rec.sentiment, "")
        return f"{sentiment_icon} {rec.summary[:200]}"
    return ""


def _get_sector_performance(db: Session, target_date: date) -> str:
    """Get sector performance from idx_daily_summary grouped by sector code."""
    try:
        rows = db.execute(text("""
            SELECT ticker, change_pct
            FROM idx_daily_summary
            WHERE date = :dt AND ticker LIKE 'IDX%'
            ORDER BY change_pct DESC
        """), {"dt": target_date}).fetchall()
        if rows:
            parts = [f"{r.ticker.replace('IDX30','').replace('IDX','')}({r.change_pct:+.1f}%)"
                     for r in rows[:8] if r.change_pct is not None]
            return "Sektor: " + " | ".join(parts)
    except Exception:
        pass
    return ""


def _get_market_context(db: Session, target_date: date) -> str:
    from app.models.idx_daily_summary import IdxDailySummary
    ihsg = (
        db.query(IdxDailySummary)
        .filter(IdxDailySummary.date <= target_date,
                IdxDailySummary.ticker == "COMPOSITE")
        .order_by(IdxDailySummary.date.desc())
        .first()
    )
    if not ihsg:
        return "Data IHSG tidak tersedia."

    net_asing = (ihsg.foreign_buy or 0) - (ihsg.foreign_sell or 0)
    nilai_T = round((ihsg.nilai or 0) / 1e12, 2)
    return (
        f"IHSG: {ihsg.close:,.0f} ({ihsg.change_pct:+.2f}%) | "
        f"Nilai transaksi: Rp {nilai_T}T | "
        f"Net Asing IHSG: {net_asing:+,.0f} lot"
    )


# ── prompt builder ─────────────────────────────────────────────────────────────

def _build_prompt(candidates: dict[str, dict], market_ctx: str,
                  target_date: date, db: Session,
                  global_ctx: str = "", sector_ctx: str = "") -> str:
    lines = [
        f"=== KONTEKS PASAR GLOBAL ({target_date}) ===",
        global_ctx or "Data global tidak tersedia.",
        "",
        "=== IHSG & DOMESTIK ===",
        market_ctx,
    ]
    if sector_ctx:
        lines.append(sector_ctx)
    lines += [
        "",
        f"=== KANDIDAT SAHAM ({len(candidates)} saham unik) ===",
        "Sumber: PrePump (smart money streak), ARA (momentum+broker), Akumulasi (konsolidasi)",
        "CATATAN: Ini adalah data MENTAH, bukan ranking skor sinyal.",
        "",
    ]

    # Sort by number of overlapping signals (multi-signal first)
    sorted_tickers = sorted(candidates.keys(),
                            key=lambda t: len(candidates[t]["signals"]),
                            reverse=True)

    for tk in sorted_tickers:
        c = candidates[tk]
        sid = c.get("stock_id")
        if not sid:
            continue

        ohlcv = _get_ohlcv(db, sid, target_date, days=15)
        ff    = _get_foreign_flow(db, sid, target_date, days=5)
        bflow = _get_broker_net(db, tk, target_date, days=5)
        fund  = _get_fundamental(db, sid)

        signals_str = "+".join(s.upper() for s in c["signals"])
        mktcap_str  = f"Rp{fund.get('mktcap_T','?')}T" if fund.get('mktcap_T') else ""
        pe_str      = f"PE:{fund.get('pe','?')}x" if fund.get('pe') else ""
        pbv_str     = f"PBV:{fund.get('pbv','?')}x" if fund.get('pbv') else ""

        lines.append(
            f"[{tk}] {c['name']} | {c['sector']} | {mktcap_str} {pe_str} {pbv_str} | {signals_str}"
        )

        # Close prices compact
        if ohlcv:
            closes    = ",".join(f"{r['c']:.0f}" for r in ohlcv)
            last_close = ohlcv[-1]['c'] if ohlcv else 0
            # volume ratio vs avg
            vols = [r['v'] for r in ohlcv if r['v']]
            avg_vol = sum(vols[:-1]) / max(len(vols)-1, 1) if len(vols) > 1 else 1
            vol_ratio = round(vols[-1] / avg_vol, 1) if avg_vol and vols else 0
            lines.append(f"  Close 15h: {closes}")
            lines.append(f"  Harga terakhir: {last_close:,.0f} | Vol/avg: {vol_ratio}x")

        # Foreign flow
        if ff:
            net_str = " ".join(f"{r['net']:+,.0f}" for r in ff)
            lines.append(f"  Asing net 5h (lot): {net_str}")

        # Broker net
        if bflow:
            buyers  = [b for b in bflow if b['net_idr'] > 0][:3]
            sellers = [b for b in bflow if b['net_idr'] < 0][:3]
            buy_str  = " ".join(f"{b['broker']}:{b['net_idr']:+.0f}M" for b in buyers)
            sell_str = " ".join(f"{b['broker']}:{b['net_idr']:+.0f}M" for b in sellers)
            lines.append(f"  Broker net 5h: [{buy_str}] vs [{sell_str}]")

        # Signal details
        if "prepump" in c["signals"] and "prepump" in c:
            p = c["prepump"]
            lines.append(
                f"  PREPUMP → Asing streak: {p['asing_streak']}h | "
                f"Bandar: {p['bandar_accdist']} | Vol trend: {p['volume_trend']} | "
                f"Range 5h: {p['price_range_5d']}%"
            )
        if "ara" in c["signals"] and "ara" in c:
            a = c["ara"]
            lines.append(
                f"  ARA({a['confidence']}) → Vol: {a['volume_ratio']}x | "
                f"Up-days: {a['consecutive_up']} | HHI broker: {a['broksum_hhi']} | "
                f"Pattern-A: {a['pattern_a']} | 52wHigh: {a['pct_from_52w_high']}%"
            )
        if "acc" in c["signals"] and "acc" in c:
            ac = c["acc"]
            lines.append(
                f"  AKUMULASI → Konsolidasi: {ac['consecutive_days']}h | "
                f"MA-spread: {ac['ma_spread_pct']}% | Vol-divergence: {ac['volume_divergence']} | "
                f"Bandar: {ac['bandar_accdist']}"
            )

        # Trading plan anchors from signal tables (Opsi A)
        entry_vals, stop_vals, target_vals = [], [], []
        if "prepump" in c["signals"] and "prepump" in c:
            p_data = c["prepump"]
            if p_data.get("entry"):   entry_vals.append(f"{p_data['entry']:.0f}")
            if p_data.get("stop"):    stop_vals.append(f"{p_data['stop']:.0f}")
            if p_data.get("target1"): target_vals.append(f"{p_data['target1']:.0f}")
            if p_data.get("target2"): target_vals.append(f"{p_data['target2']:.0f}(T2)")
        if "acc" in c["signals"] and "acc" in c:
            a_data = c["acc"]
            if a_data.get("entry"):   entry_vals.append(f"{a_data['entry']:.0f}")
            if a_data.get("stop"):    stop_vals.append(f"{a_data['stop']:.0f}")
            if a_data.get("target1"): target_vals.append(f"{a_data['target1']:.0f}")
        if "ara" in c["signals"] and "ara" in c:
            ar = c["ara"]
            if ar.get("close"):     entry_vals.append(f"~{ar['close']:.0f}")
            if ar.get("ara_price"): target_vals.append(f"{ar['ara_price']:.0f}(ARA)")
        if entry_vals or stop_vals or target_vals:
            parts = []
            if entry_vals:  parts.append(f"entry ~{'/'.join(dict.fromkeys(entry_vals))}")
            if stop_vals:   parts.append(f"stop {'/'.join(dict.fromkeys(stop_vals))}")
            if target_vals: parts.append(f"target {'/'.join(dict.fromkeys(target_vals))}")
            lines.append(f"  Rencana (sistem): {' | '.join(parts)}")

        lines.append("")

    lines += [
        "=== INSTRUKSI ===",
        "Analisa semua saham di atas secara HOLISTIK menggunakan SEMUA konteks yang tersedia:",
        "1. Kondisi global (S&P, DXY, Gold, Oil, VIX) — risk-on/risk-off, commodity play",
        "2. IHSG & sektor — apakah sektor saham ini sedang hot atau cold",
        "3. Market brief — isu makro/berita pasar terkini",
        "4. Data flow (asing, broker) — akumulasi genuine vs distribusi",
        "5. Berita fundamental per saham — katalis atau risiko spesifik",
        "Cari saham yang SEMUA faktor mendukung: global kondusif + sektor kuat + asing beli + berita positif.",
        "Jika VIX tinggi atau DXY naik kuat, tingkatkan threshold — rekomendasikan lebih sedikit saham.",
        "Jika ada berita negatif per saham, masukkan ke daftar hindari meskipun flownya bagus.",
        "",
        "Output HANYA JSON valid (tanpa markdown, tanpa teks lain) dengan format:",
        """
{
  "market_view": "string - kondisi pasar hari ini dan implikasinya",
  "top_picks": [
    {
      "ticker": "XXXX",
      "conviction": "TINGGI|SEDANG|RENDAH",
      "signals": ["prepump","ara","acc"],
      "entry": 0,
      "target": 0,
      "stop": 0,
      "horizon": "X-Y hari",
      "alasan": "string - penjelasan singkat kenapa layak beli",
      "risiko": "string - risiko spesifik saham ini"
    }
  ],
  "watchlist": [{"ticker": "XXXX", "alasan": "string"}],
  "hindari": [{"ticker": "XXXX", "alasan": "string - kenapa dihindari"}],
  "risiko_pasar": "string - risiko makro/pasar hari ini",
  "confidence": "TINGGI|SEDANG|RENDAH"
}""",
    ]

    return "\n".join(lines)


# ── AI call ────────────────────────────────────────────────────────────────────

def _call_ai(prompt: str, model: str) -> tuple[Optional[str], int, int]:
    """Returns (response_text, input_tokens, output_tokens)."""
    import httpx
    api_key = settings.OPENROUTER_API_KEY
    if not api_key:
        return None, 0, 0

    system = (
        "You are an expert Indonesian stock market (IDX/BEI) analyst. "
        "Analyze the raw market data provided and identify genuine smart money accumulation. "
        "Be critical — not every candidate is worth buying. "
        "Output ONLY valid JSON, no markdown fences, no explanatory text."
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": prompt},
        ],
        "max_tokens": 4000,
        "temperature": 0.2,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "HTTP-Referer": "https://stock.fortunasn.my.id",
        "X-Title": "IDX Signal - AI Analyst",
        "Content-Type": "application/json",
    }

    try:
        resp = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            json=payload, headers=headers, timeout=120,
        )
        resp.raise_for_status()
        data  = resp.json()
        text  = data["choices"][0]["message"]["content"].strip()
        usage = data.get("usage", {})
        return text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    except Exception as e:
        logger.error(f"AI call failed ({model}): {e}")
        return None, 0, 0


def _parse_json(raw: str) -> Optional[dict]:
    """Extract JSON from AI response (handles markdown fences)."""
    if not raw:
        return None
    text = raw.strip()
    # Strip markdown fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find JSON block
        import re
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except Exception:
                pass
    return None


# ── main entry ─────────────────────────────────────────────────────────────────

def run_ai_analysis(db: Session, target_date: Optional[date] = None) -> Optional[dict]:
    """Run full AI analysis for target_date. Stores result in DB. Returns parsed result."""
    if target_date is None:
        target_date = date.today()

    from app.models.ai_recommendation import AiDailyAnalysis

    # Skip if already done today — reconstruct full dict so callers can use .get()
    existing = db.query(AiDailyAnalysis).filter(AiDailyAnalysis.date == target_date).first()
    if existing and existing.top_picks and not existing.error:
        logger.info(f"AI analysis for {target_date} already exists, returning cached")
        return {
            "market_view": existing.market_view,
            "top_picks":   json.loads(existing.top_picks),
            "watchlist":   json.loads(existing.watch_list)  if existing.watch_list  else [],
            "hindari":     json.loads(existing.avoid_list)  if existing.avoid_list  else [],
            "risiko_pasar": existing.key_risks,
            "confidence":  existing.confidence,
        }

    logger.info(f"Starting AI analysis for {target_date}")

    candidates = _get_candidates(db, target_date)
    if not candidates:
        logger.warning(f"No candidates found for {target_date} — skipping AI analysis")
        return None

    # Count per source
    n_prepump = sum(1 for c in candidates.values() if "prepump" in c["signals"])
    n_ara     = sum(1 for c in candidates.values() if "ara"     in c["signals"])
    n_acc     = sum(1 for c in candidates.values() if "acc"     in c["signals"])

    market_ctx = _get_market_context(db, target_date)
    global_ctx = _get_global_market()
    sector_ctx = _get_sector_performance(db, target_date)
    prompt     = _build_prompt(candidates, market_ctx, target_date, db,
                               global_ctx=global_ctx,
                               sector_ctx=sector_ctx)

    logger.info(f"Prompt built: {len(candidates)} candidates, ~{len(prompt)//4} est tokens")

    # Try primary model, fallback if needed
    model = settings.AI_ANALYSIS_MODEL or PRIMARY_MODEL
    raw, tok_in, tok_out = _call_ai(prompt, model)

    if raw is None and model != FALLBACK_MODEL:
        logger.info(f"Primary model failed, trying fallback {FALLBACK_MODEL}")
        raw, tok_in, tok_out = _call_ai(prompt, FALLBACK_MODEL)
        model = FALLBACK_MODEL

    parsed = _parse_json(raw) if raw else None

    # Cost estimate (rough)
    prices = {
        PRIMARY_MODEL:  (0.0, 0.0),
        FALLBACK_MODEL: (1.25, 10.0),
    }
    p_in, p_out = prices.get(model, (0.5, 2.0))
    cost = (tok_in * p_in + tok_out * p_out) / 1_000_000

    # Upsert result
    rec = existing or AiDailyAnalysis(date=target_date)
    rec.model_used       = model
    rec.candidates_count = len(candidates)
    rec.prepump_count    = n_prepump
    rec.ara_count        = n_ara
    rec.acc_count        = n_acc
    rec.tokens_input     = tok_in
    rec.tokens_output    = tok_out
    rec.cost_usd         = round(cost, 6)
    rec.raw_response     = raw

    if parsed:
        rec.market_view = parsed.get("market_view")
        rec.top_picks   = json.dumps(parsed.get("top_picks", []), ensure_ascii=False)
        rec.watch_list  = json.dumps(parsed.get("watchlist",  []), ensure_ascii=False)
        rec.avoid_list  = json.dumps(parsed.get("hindari",    []), ensure_ascii=False)
        rec.key_risks   = parsed.get("risiko_pasar")
        rec.confidence  = parsed.get("confidence")
        rec.error       = None
        logger.info(f"AI analysis done: {len(parsed.get('top_picks', []))} picks, cost=${cost:.5f}")
    else:
        rec.error = f"Failed to parse JSON. Raw: {str(raw)[:300]}"
        logger.error(f"AI analysis parse failed: {rec.error}")

    if not existing:
        db.add(rec)
    db.commit()

    return parsed


def send_telegram_summary(parsed: dict, target_date: date):
    """Send top picks to Telegram."""
    if not parsed:
        return
    from app.api.v1.telegram import _send

    picks = parsed.get("top_picks", [])[:5]
    if not picks:
        return

    lines = [f"🤖 <b>AI Analysis {target_date}</b>"]
    lines.append(f"📊 {parsed.get('market_view', '')[:120]}")
    lines.append("")

    for i, p in enumerate(picks, 1):
        conv_icon = {"TINGGI": "🔴", "SEDANG": "🟡", "RENDAH": "🟢"}.get(p.get("conviction", ""), "⚪")
        sigs = ",".join(p.get("signals", []))
        lines.append(
            f"{i}. {conv_icon} <b>{p['ticker']}</b> [{sigs}]\n"
            f"   Entry: {p.get('entry','-')} | Target: {p.get('target','-')} | Stop: {p.get('stop','-')}\n"
            f"   Horizon: {p.get('horizon','-')}\n"
            f"   {p.get('alasan','')[:150]}"
        )

    risks = parsed.get("risiko_pasar", "")
    if risks:
        lines.append(f"\n⚠️ Risiko pasar: {risks[:200]}")

    conf = parsed.get("confidence", "")
    lines.append(f"\nKonfidence AI: {conf} | Model: {parsed.get('_model', 'AI')}")
    _send("\n".join(lines))
