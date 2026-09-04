"""Telegram bot — long-polling mode (no webhook needed).

Commands:
  /token <jwt>       — update Stockbit token in-memory (no SSH needed)
  /backfill [months] — restart Stockbit historical backfill
  /status            — show app status, token expiry, backfill progress
  /help              — list commands

Security: only accepts messages from TELEGRAM_CHAT_ID.
"""
import logging
import os
import threading
import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/telegram", tags=["telegram"])

_stop_event = threading.Event()


# ── helpers ───────────────────────────────────────────────────────────────────

def _authorized(chat_id) -> bool:
    return str(chat_id) == str(settings.TELEGRAM_CHAT_ID)


def _send(text: str):
    if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
        return
    try:
        httpx.post(
            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"},
            timeout=10,
        )
    except Exception as e:
        logger.error(f"Telegram send failed: {e}")


# ── command handler ───────────────────────────────────────────────────────────

def _handle(message: dict):
    chat_id  = message.get("chat", {}).get("id")
    text     = (message.get("text") or "").strip()
    username = message.get("from", {}).get("username", "unknown")

    if not _authorized(chat_id):
        logger.warning(f"Telegram: unauthorized from chat_id={chat_id} (@{username})")
        return

    if not text.startswith("/"):
        return

    parts = text.split(maxsplit=1)
    cmd   = parts[0].lower().split("@")[0]   # strip @botname suffix
    arg   = parts[1].strip() if len(parts) > 1 else ""

    logger.info(f"Telegram command {cmd!r} from @{username}")

    # ── /token <jwt> ──────────────────────────────────────────────────────────
    if cmd == "/token":
        if not arg:
            _send("❌ Usage: <code>/token YOUR_JWT_HERE</code>")
            return

        try:
            from pathlib import Path
            from app.services.stockbit_fetcher import set_token, _decode_jwt_exp
            set_token(arg)
            os.environ["STOCKBIT_TOKEN"] = arg

            # Write to token file so backfill subprocesses can pick it up
            token_file = Path("/app/data/stockbit_token.txt")
            token_file.parent.mkdir(parents=True, exist_ok=True)
            token_file.write_text(arg)

            exp = _decode_jwt_exp(arg)
            exp_str = exp.strftime("%Y-%m-%d %H:%M UTC") if exp else "unknown"
            _send(
                f"✅ <b>Stockbit token updated</b>\n"
                f"Expires: {exp_str}\n"
                f"Length: {len(arg)} chars\n"
                f"Saved to token file ✓"
            )
            logger.info(f"Stockbit token updated via Telegram from @{username}, expires {exp_str}")
        except Exception as e:
            _send(f"❌ Token update failed: {e}")
            logger.error(f"Token update via Telegram failed: {e}")

    # ── /set_refresh_token <refresh_token> ───────────────────────────────────
    elif cmd == "/set_refresh_token":
        if not arg:
            _send(
                "❌ Usage: <code>/set_refresh_token YOUR_REFRESH_TOKEN</code>\n\n"
                "Cara dapat refresh token:\n"
                "1. Buka Stockbit di browser\n"
                "2. DevTools → Application → Local Storage → stockbit.com\n"
                "3. Cari key <code>refresh_token</code> atau <code>refreshToken</code>\n"
                "4. Copy nilainya dan paste di sini"
            )
            return
        try:
            from pathlib import Path
            from app.services import stockbit_fetcher as sf
            sf._token_cache["refresh_token"] = arg
            rt_file = Path("/app/data/stockbit_refresh_token.txt")
            rt_file.parent.mkdir(parents=True, exist_ok=True)
            rt_file.write_text(arg)
            _send(
                f"✅ <b>Refresh token saved</b>\n"
                f"Length: {len(arg)} chars\n"
                f"Bot akan auto-renew JWT saat expired."
            )
            logger.info(f"Refresh token set via Telegram from @{username}")
        except Exception as e:
            _send(f"❌ Gagal simpan refresh token: {e}")

    # ── /status ───────────────────────────────────────────────────────────────
    elif cmd == "/status":
        from app.services import stockbit_fetcher as sf
        from app.database import SessionLocal
        from sqlalchemy import text

        lines = ["<b>📊 IDX Signal Status</b>"]

        # Trigger get_token() to auto-load from file/env into cache
        try:
            sf.get_token()
        except Exception:
            pass
        token = sf._token_cache.get("access_token")
        exp   = sf._token_cache.get("expires_at")
        if token and exp:
            now = datetime.now(timezone.utc)
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            ttl_h = (exp - now).total_seconds() / 3600
            lines.append(f"🔑 Token: {'✅' if ttl_h > 0 else '❌ EXPIRED'} (expires in {ttl_h:.1f}h)")
        else:
            lines.append("🔑 Token: ❌ not set")

        try:
            db = SessionLocal()
            n_stocks   = db.execute(text("SELECT COUNT(*) FROM stocks WHERE is_active=true")).scalar()
            n_signals  = db.execute(text("SELECT COUNT(*) FROM buy_signals WHERE signal_date = CURRENT_DATE")).scalar()
            n_prepump  = db.execute(text("SELECT COUNT(*) FROM prepump_signals WHERE signal_date = CURRENT_DATE")).scalar()
            last_price = db.execute(text("SELECT MAX(date) FROM daily_prices")).scalar()
            db.close()
            lines.append(f"📈 Stocks: {n_stocks} active")
            lines.append(f"🟢 Buy signals today: {n_signals}")
            lines.append(f"⚡ Pre-pump today: {n_prepump}")
            lines.append(f"📅 Last price data: {last_price}")
        except Exception as e:
            lines.append(f"DB: error ({e})")

        try:
            import json
            from pathlib import Path
            state_file = Path("/app/data/stockbit_backfill_state.json")
            if state_file.exists():
                state = json.loads(state_file.read_text())
                done  = sum(len(v) for v in state["done"].values())
                total = 959 * 24
                lines.append(f"🔄 Backfill bulanan: {done}/{total} ({done/total*100:.1f}%)")
        except Exception:
            pass

        try:
            import json
            from pathlib import Path
            daily_file = Path("/app/data/stockbit_daily_backfill_state.json")
            if daily_file.exists():
                state = json.loads(daily_file.read_text())
                done  = sum(len(v) for v in state["done"].values())
                tickers = len(state["done"])
                lines.append(f"📅 Backfill harian: {tickers} ticker selesai | {done} slot")
        except Exception:
            pass

        _send("\n".join(lines))

    # ── /backfill [months] ────────────────────────────────────────────────────
    elif cmd == "/backfill":
        months = 24
        if arg:
            try:
                months = int(arg)
            except ValueError:
                _send("❌ Usage: /backfill [months] (e.g. /backfill 24)")
                return

        token = os.environ.get("STOCKBIT_TOKEN", "")
        if not token:
            _send("❌ No Stockbit token set. Run /token &lt;jwt&gt; first.")
            return

        try:
            import subprocess
            cmd_str = (
                f"nohup python /app/backfill_stockbit.py "
                f"--per-run 959 --months-back {months} "
                f"--delay-min 2.0 --delay-max 2.5 "
                f"> /tmp/backfill.log 2>&1 &"
            )
            proc = subprocess.Popen(
                ["bash", "-c", cmd_str],
                env={**os.environ, "STOCKBIT_TOKEN": token},
                close_fds=True,
            )
            _send(
                f"🔄 <b>Backfill started</b>\n"
                f"Months: {months}\n"
                f"PID: {proc.pid}\n"
                f"Log: /tmp/backfill.log\n\n"
                f"Check progress with /status"
            )
            logger.info(f"Backfill started via Telegram by @{username}, PID={proc.pid}")
        except Exception as e:
            _send(f"❌ Backfill failed to start: {e}")
            logger.error(f"Backfill start via Telegram failed: {e}")

    # ── /backfill_daily [days] ────────────────────────────────────────────────
    elif cmd == "/backfill_daily":
        days = 60
        if arg:
            try:
                days = int(arg)
                if days < 1 or days > 720:
                    _send("❌ days harus antara 1-720. Contoh: /backfill_daily 360")
                    return
            except ValueError:
                _send("❌ Usage: <code>/backfill_daily [days]</code> (default: 60)\nContoh: /backfill_daily 360")
                return

        def _run():
            try:
                import subprocess
                import os
                token = os.environ.get("STOCKBIT_TOKEN", "")
                cmd_str = (
                    f"nohup python /app/backfill_stockbit.py "
                    f"--daily --all-stocks --per-run 0 "
                    f"--days-back {days} "
                    f"--delay-min 2.0 --delay-max 4.0 "
                    f"> /app/data/backfill_daily.log 2>&1 &"
                )
                proc = subprocess.Popen(
                    ["sh", "-c", cmd_str],
                    env={**os.environ, "STOCKBIT_TOKEN": token},
                    close_fds=True,
                )
                _send(
                    f"🔄 <b>Daily backfill dimulai (semua saham)</b>\n"
                    f"Days back: {days} hari kalender\n"
                    f"Tickers: semua saham aktif (~958)\n"
                    f"PID: {proc.pid}\n"
                    f"Skip jika data sudah ada ✓\n\n"
                    f"Cek progress: /status atau\n"
                    f"<code>tail -f /app/data/backfill_daily.log</code>"
                )
                logger.info(f"Daily backfill started via Telegram by @{username}, days={days}, PID={proc.pid}")
            except Exception as e:
                _send(f"❌ Daily backfill gagal start: {e}")
                logger.error(f"Daily backfill via Telegram failed: {e}")

        import threading
        threading.Thread(target=_run, daemon=True).start()

    # ── /fetch_stockbit [YYYY-MM-DD] ──────────────────────────────────────────
    elif cmd == "/fetch_stockbit":
        from datetime import date as date_cls
        target = date_cls.today()
        if arg:
            try:
                target = date_cls.fromisoformat(arg)
            except ValueError:
                _send("❌ Format tanggal salah. Contoh: <code>/fetch_stockbit 2026-04-13</code>")
                return

        _send(f"🔄 Memulai Stockbit fetch untuk <b>{target}</b>...\n⏭ Skip ticker yang sudah ada")

        def _run():
            try:
                from app.workers.jobs import job_fetch_stockbit_broker
                job_fetch_stockbit_broker(target_date=target, notify=True)
            except Exception as e:
                _send(f"❌ Fetch gagal: {e}")
                logger.error(f"fetch_stockbit via Telegram failed: {e}")

        import threading
        threading.Thread(target=_run, daemon=True).start()

    # ── /help ─────────────────────────────────────────────────────────────────
    elif cmd == "/help":
        _send(
            "<b>IDX Signal Bot Commands</b>\n\n"
            "/ai on|off|now|status — AI daily analysis\n"
            "/token &lt;jwt&gt; — Update Stockbit JWT token (24h)\n"
            "/set_refresh_token &lt;token&gt; — Simpan refresh token untuk auto-renew\n"
            "/fetch_stockbit [YYYY-MM-DD] — Fetch Stockbit hari ini\n"
            "/backfill_daily [days] — Daily backfill semua saham (default 60)\n"
            "/backfill [months] — Backfill bulanan (default 24)\n"
            "/status — App status, token, progress\n"
            "/help — This message\n\n"
            "<i>Get JWT: DevTools → Network → any stockbit request\n"
            "→ Authorization header → copy setelah 'Bearer '\n\n"
            "Get refresh token: DevTools → Application\n"
            "→ Local Storage → stockbit.com → cari 'refresh_token'</i>"
        )

    # ── /ai [on|off|now] ──────────────────────────────────────────────────────
    elif cmd == "/ai":
        sub = arg.lower().strip() if arg else ""

        if sub == "on":
            os.environ["AI_ANALYSIS_ENABLED"] = "true"
            # Persist to settings (runtime only — restart reads .env)
            from app.config import settings as _s
            object.__setattr__(_s, "AI_ANALYSIS_ENABLED", True)
            _send(
                "✅ <b>AI Analysis diaktifkan</b>\n"
                "Akan berjalan otomatis jam 04:00 WIB setiap hari bursa.\n"
                "Gunakan /ai now untuk jalankan sekarang."
            )

        elif sub == "off":
            os.environ["AI_ANALYSIS_ENABLED"] = "false"
            from app.config import settings as _s
            object.__setattr__(_s, "AI_ANALYSIS_ENABLED", False)
            _send("⏹ AI Analysis dinonaktifkan.")

        elif sub == "now":
            _send("🤖 Memulai AI analysis sekarang...")

            def _run():
                try:
                    from datetime import date
                    from sqlalchemy import text
                    from app.database import SessionLocal
                    from app.services.ai_analyst import run_ai_analysis, send_telegram_summary
                    from app.config import settings as _s
                    db = SessionLocal()
                    # Find latest date with signal data (handles weekends/holidays)
                    latest = db.execute(text("""
                        SELECT GREATEST(
                            (SELECT MAX(signal_date) FROM prepump_signals),
                            (SELECT MAX(scan_date)   FROM ara_signals),
                            (SELECT MAX(signal_date) FROM accumulation_signals)
                        )
                    """)).scalar()
                    target = latest or date.today()
                    _send(f"📅 Menganalisa data tanggal <b>{target}</b>...")
                    parsed = run_ai_analysis(db, target_date=target)
                    db.close()
                    if parsed:
                        parsed["_model"] = _s.AI_ANALYSIS_MODEL or "AI"
                        send_telegram_summary(parsed, target)
                    else:
                        _send("❌ AI analysis gagal atau tidak ada kandidat.")
                except Exception as e:
                    _send(f"❌ AI analysis error: {e}")
                    logger.error(f"AI analysis via Telegram failed: {e}")

            import threading
            threading.Thread(target=_run, daemon=True).start()

        elif sub == "status":
            from app.config import settings as _s
            from app.database import SessionLocal
            from app.models.ai_recommendation import AiDailyAnalysis
            db = SessionLocal()
            latest = db.query(AiDailyAnalysis).order_by(AiDailyAnalysis.date.desc()).first()
            db.close()
            status_icon = "✅" if _s.AI_ANALYSIS_ENABLED else "⏹"
            model = _s.AI_ANALYSIS_MODEL or "openai/gpt-oss-120b:free"
            lines = [
                f"{status_icon} <b>AI Analysis</b>",
                f"Status: {'Aktif' if _s.AI_ANALYSIS_ENABLED else 'Nonaktif'}",
                f"Model: {model}",
            ]
            if latest:
                import json
                picks = json.loads(latest.top_picks) if latest.top_picks else []
                lines += [
                    f"Terakhir: {latest.date} ({len(picks)} picks)",
                    f"Cost: ${latest.cost_usd:.5f} | Tokens: {latest.tokens_input}in/{latest.tokens_output}out",
                    f"Confidence: {latest.confidence}",
                ]
            _send("\n".join(lines))

        else:
            _send(
                "<b>AI Analysis Commands:</b>\n"
                "/ai on — aktifkan (jam 04:00 WIB otomatis)\n"
                "/ai off — nonaktifkan\n"
                "/ai now — jalankan sekarang\n"
                "/ai status — lihat status & hasil terakhir"
            )

    else:
        _send(f"Unknown command: {cmd}. Try /help")


# ── polling loop ──────────────────────────────────────────────────────────────

def _polling_loop():
    """Long-poll Telegram getUpdates. Runs in a daemon thread."""
    if not settings.TELEGRAM_BOT_TOKEN:
        logger.info("Telegram polling: no BOT_TOKEN, skipping")
        return

    # Clear any pending webhook so polling works
    try:
        httpx.post(
            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/deleteWebhook",
            json={"drop_pending_updates": False},
            timeout=10,
        )
        logger.info("Telegram: webhook cleared, polling started")
    except Exception as e:
        logger.warning(f"Telegram: could not clear webhook: {e}")

    offset = None
    base_url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}"

    while not _stop_event.is_set():
        try:
            params = {"timeout": 30, "allowed_updates": ["message"]}
            if offset is not None:
                params["offset"] = offset

            resp = httpx.get(f"{base_url}/getUpdates", params=params, timeout=40)
            data = resp.json()

            if not data.get("ok"):
                logger.warning(f"Telegram getUpdates error: {data}")
                time.sleep(5)
                continue

            for update in data.get("result", []):
                offset = update["update_id"] + 1
                message = update.get("message") or update.get("edited_message")
                if message:
                    try:
                        _handle(message)
                    except Exception as e:
                        logger.error(f"Telegram handle error: {e}")

        except httpx.TimeoutException:
            # Normal for long-poll — just loop again
            continue
        except Exception as e:
            logger.error(f"Telegram polling error: {e}")
            time.sleep(10)


def start_polling():
    """Start the Telegram polling loop in a background daemon thread."""
    t = threading.Thread(target=_polling_loop, name="telegram-polling", daemon=True)
    t.start()
    logger.info("Telegram polling thread started")


def stop_polling():
    _stop_event.set()
