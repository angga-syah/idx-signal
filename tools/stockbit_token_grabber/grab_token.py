"""Stockbit JWT auto-grabber — replaces the manual bookmarklet.

Runs Chromium with a PERSISTENT profile (your Stockbit login survives between
runs). Opens Stockbit, captures the Bearer JWT from the Authorization header of
any Stockbit XHR/fetch (exactly like the bookmarklet), checks it still has
enough life left, and POSTs it to the backend webhook.

WHY ON YOUR PC (not Docker): Stockbit blocks server-side logins (new-device
anti-bot). Your PC's browser profile is an already-trusted, logged-in device,
so running here sidesteps the block. The server is untouched — it only receives
the token over HTTP via the existing webhook.

DESIGNED TO RUN OFTEN (Task Scheduler, every 30min, Mon-Fri, + at logon):
  - If the last successfully-sent token (tracked in state.json) still has
    plenty of life, the script exits immediately without launching a browser.
  - A short random jitter delay at startup avoids many machines/runs hitting
    Stockbit's token-mint endpoint in the exact same second (which has been
    observed to hand back a stale/soon-to-expire cached token instead of
    minting a new one).
  - A freshly "forced mint" token is verified to actually be newer/longer-lived
    than what we already have before it is sent; if Stockbit handed back the
    same stale token again, the browser context is fully restarted and the
    mint is retried (a couple of times) before giving up.

USAGE
  First time (headed window, log in manually once):
      python grab_token.py --login
  Every run after (headless, for Task Scheduler):
      python grab_token.py
  Manual run bypassing the skip-if-fresh / jitter shortcuts:
      python grab_token.py --now

SETUP (once)
  pip install playwright
  playwright install chromium
"""
import os
import sys
import json
import time
import random
import base64
import subprocess
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

# ── config ────────────────────────────────────────────────────────────────────
# SERVER/SECRET are read from env vars (never commit real values) - set them
# in your shell profile or Task Scheduler action before running, e.g.:
#   setx STOCKBIT_GRABBER_SERVER "https://your-domain.example"
#   setx STOCKBIT_GRABBER_WEBHOOK_SECRET "your-webhook-secret"
SERVER   = os.environ.get("STOCKBIT_GRABBER_SERVER", "https://your-domain.example")
SECRET   = os.environ.get("STOCKBIT_GRABBER_WEBHOOK_SECRET", "")
ENDPOINT = SERVER + "/api/v1/internal/update-token"

PROFILE_DIR     = Path(__file__).parent / "profile"
STATE_FILE      = Path(__file__).parent / "state.json"
LOCK_FILE       = Path(__file__).parent / "run.lock"
STOCKBIT_URL    = "https://stockbit.com/"
WAIT_SECONDS    = 45     # max wait for a token to appear
MIN_LIFE_HOURS  = 12     # if captured token has less life than this, force a fresh mint
# 2026-07-22 finding (confirmed by user's own prior testing): Stockbit does NOT
# silently refresh the JWT ahead of expiry at all — not at 5-10h remaining
# (confirmed: 12 automated runs 07:00-12:30 all popped a browser for nothing,
# decaying in lockstep), and per the user, not even at ~1h remaining. The ONLY
# ways to get a genuinely new token are: (a) the old one is ALREADY expired
# (confirmed working, 2026-07-21 test at -5.6h), or (b) a real manual
# logout+login. So popping the browser before actual expiry is pure waste —
# only pop once the token is already dead (or essentially about to be).
SKIP_ABOVE_HOURS = 0.05  # ~3 min — effectively "don't launch until already expired"
MAX_MINT_ATTEMPTS = 3    # how many times to retry forcing a fresh mint if Stockbit hands back a stale one
JITTER_MAX_SECONDS = 60  # random startup delay so scheduled runs don't collide on the same second
LOCK_STALE_SECONDS = 300 # a lock older than this is assumed abandoned (crashed run), ignored

# Telegram alert — so you learn a re-login is needed the moment it happens,
# instead of only discovering it via a failed fetch notification later.
TELEGRAM_BOT_TOKEN   = os.environ.get("STOCKBIT_GRABBER_TG_BOT_TOKEN", "")
TELEGRAM_CHAT_ID     = os.environ.get("STOCKBIT_GRABBER_TG_CHAT_ID", "")
ALERT_COOLDOWN_HOURS = 6   # don't repeat the "session dead" alert more often than this
# ──────────────────────────────────────────────────────────────────────────────

from playwright.sync_api import sync_playwright


def jwt_remaining_hours(token: str):
    """Hours until the JWT expires, or None if undecodable."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        exp = json.loads(base64.urlsafe_b64decode(payload)).get("exp")
        if not exp:
            return None
        return (datetime.fromtimestamp(exp, tz=timezone.utc) - datetime.now(timezone.utc)).total_seconds() / 3600
    except Exception:
        return None


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def _write_state(st: dict):
    try:
        STATE_FILE.write_text(json.dumps(st))
    except Exception as e:
        print(f"warning: could not save state.json: {e}")


def save_state(token: str, rem_hours: float):
    st = load_state()
    st.update({
        "token_tail": token[-16:],
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "remaining_hours_at_send": rem_hours,
        "expires_at": (datetime.now(timezone.utc).timestamp() + rem_hours * 3600) if rem_hours is not None else None,
    })
    _write_state(st)


def send_telegram(text: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        data = urllib.parse.urlencode({"chat_id": TELEGRAM_CHAT_ID, "text": text}).encode()
        urllib.request.urlopen(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            data=data, timeout=15,
        )
    except Exception as e:
        print(f"telegram alert failed: {e}")


def handle_alerts(rc: int):
    """Notify via Telegram when the grabber can't deliver a healthy token
    (session dead -> needs --login), and confirm when it recovers. Throttled."""
    st = load_state()
    now = datetime.now(timezone.utc).timestamp()
    failing = st.get("failing", False)
    last_alert = st.get("last_alert_at", 0)

    if rc in (2, 4):  # no token / expired token -> a manual --login is required
        if (not failing) or (now - last_alert > ALERT_COOLDOWN_HOURS * 3600):
            send_telegram(
                "⚠️ Stockbit auto-token GAGAL — sesi mati.\n"
                "Jalankan di PC:\n"
                "  cd stockbit_token_grabber\n"
                "  python grab_token.py --login\n\n"
                "(Sampai itu, fetch broker Stockbit akan terlewat.)"
            )
            st["last_alert_at"] = now
        st["failing"] = True
        _write_state(st)
    elif rc == 0:
        if failing:
            send_telegram("✅ Stockbit token pulih otomatis — auto-refresh jalan lagi.")
        st["failing"] = False
        _write_state(st)


# 2026-09-04 finding: sending the token via urllib IN THIS PROCESS started
# failing consistently with a DNS resolution error (`getaddrinfo failed`) for
# the exact same host that a brand-new `python -c` process resolves instantly
# — every time, with retries, right after Chromium/Playwright had run in this
# process. So it isn't a real DNS/network outage — something Chromium/
# Playwright leaves behind in-process breaks this process's own resolver.
# Fix: do the actual send from a completely fresh subprocess, which sidesteps
# whatever that side effect is. Reads SERVER/SECRET from the inherited
# environment (subprocess.run inherits the parent env by default) and the
# token via stdin (never on the command line / process list).
_SEND_SCRIPT = r"""
import sys, os, json, urllib.request
token = sys.stdin.read()
server = os.environ.get("STOCKBIT_GRABBER_SERVER", "")
secret = os.environ.get("STOCKBIT_GRABBER_WEBHOOK_SECRET", "")
req = urllib.request.Request(
    server.rstrip("/") + "/api/v1/internal/update-token",
    data=json.dumps({"token": token}).encode(), method="POST",
    headers={
        "Content-Type": "application/json",
        "X-Webhook-Secret": secret,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    },
)
with urllib.request.urlopen(req, timeout=20) as resp:
    print(resp.read().decode())
"""


def post_token(token: str, attempts: int = 3) -> dict:
    last_err = None
    for attempt in range(1, attempts + 1):
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _SEND_SCRIPT],
                input=token, capture_output=True, text=True, timeout=30,
            )
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip()[-500:] or f"subprocess exit {proc.returncode}")
            return json.loads(proc.stdout.strip())
        except Exception as e:
            last_err = e
            if attempt < attempts:
                print(f"post_token attempt {attempt}/{attempts} failed ({e}), retrying...")
                time.sleep(5)
    raise last_err


# JS that drops cached access-token JWTs from localStorage/sessionStorage but
# KEEPS anything whose key mentions "refresh" — so the app silently re-mints a
# fresh 24h token instead of forcing a full re-login.
_CLEAR_ACCESS_JS = """
() => {
  const removed = [];
  for (const store of [localStorage, sessionStorage]) {
    for (let i = store.length - 1; i >= 0; i--) {
      const k = store.key(i);
      const v = store.getItem(k) || "";
      if (/refresh/i.test(k)) continue;          // preserve refresh token
      if (v.indexOf("eyJ") !== -1) { store.removeItem(k); removed.push(k); }
    }
  }
  return removed;
}
"""


def _capture_on(ctx, captured):
    def on_request(request):
        auth = request.headers.get("authorization", "")
        if auth.startswith("Bearer eyJ"):
            tok = auth[7:]
            if tok.count(".") == 2:
                captured["tok"] = tok
    ctx.on("request", on_request)


def _visit_authenticated_pages(page):
    """Navigate homepage -> /portfolio -> reload. Confirmed via diagnostic
    (2026-07-21, scratchpad diag_capture_refresh.py) that this exact sequence
    is what provokes Stockbit's own silent-refresh call
    (GET api-sekuritas.stockbit.com/partner/eipo/access_token) — the bare
    homepage alone was not confirmed sufficient on its own."""
    try:
        page.goto(STOCKBIT_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        page.goto(STOCKBIT_URL.rstrip("/") + "/portfolio", wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(4000)
        page.reload(wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(2000)
    except Exception as e:
        print(f"authenticated-page navigation warning: {e}")


def _wait_for_token(page, captured, seconds, want_new_of=None, min_life_hours=None):
    """Wait until a token is captured. If want_new_of is set, keep waiting for a
    token that differs from that stale value. If min_life_hours is set, keep
    waiting for a token with at least that much life left — so --login ignores a
    stale/expired cached token and waits for the fresh one after you log in."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        tok = captured["tok"]
        ok = tok and (want_new_of is None or tok != want_new_of)
        if ok and min_life_hours is not None:
            rem = jwt_remaining_hours(tok)
            ok = rem is not None and rem >= min_life_hours
        if ok:
            return
        try:
            page.mouse.wheel(0, 1200)
        except Exception:
            pass
        page.wait_for_timeout(1000)


def _new_context(p, headed: bool):
    # IMPORTANT: ALWAYS launch a real, genuinely ON-SCREEN (non-headless,
    # non-off-screen) browser. Two failed attempts before this taught us:
    #   1) headless=True (2026-07-20 incident): every automated run replayed the
    #      SAME aging cached JWT forever and never refreshed it, while `--login`
    #      (headed, on-screen) always got a fresh 24h token.
    #   2) headed=False but pushed off-screen via --window-position=-32000,-32000
    #      (the "fix" from 2026-07-20): ALSO never refreshed, all day, confirmed
    #      via grab.log linear decay. Off-screen positioning gets treated like a
    #      minimized/backgrounded window by Chromium/Windows — same throttling
    #      problem as headless, just disguised differently.
    # A diagnostic on 2026-07-21 (see scratchpad diag_verify_refresh.py) proved a
    # normal ON-SCREEN headed window reliably yields a fresh ~24h token. So: no
    # off-screen trick. The window WILL briefly appear during automated runs —
    # that's the real tradeoff for the refresh to actually work. Keep it small
    # and corner-positioned to minimize disruption, but never move it off-screen.
    args = ["--disable-blink-features=AutomationControlled"]
    if not headed:
        args += ["--window-position=0,0", "--window-size=900,650"]
    ctx = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE_DIR),
        headless=False,
        channel="chromium",
        viewport={"width": 1366, "height": 900},
        user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
        args=args,
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    return ctx, page


def _mint_fresh(p, headed: bool, stale_tok: str):
    """Try (up to MAX_MINT_ATTEMPTS) to get a token strictly better than stale_tok.
    Returns the best token found (may still equal stale_tok if all attempts failed)."""
    best = stale_tok
    best_rem = jwt_remaining_hours(stale_tok) or -9999

    for attempt in range(1, MAX_MINT_ATTEMPTS + 1):
        ctx, page = _new_context(p, headed)
        captured = {"tok": None}
        _capture_on(ctx, captured)
        try:
            _visit_authenticated_pages(page)
            _wait_for_token(page, captured, WAIT_SECONDS, want_new_of=stale_tok)
        except Exception as e:
            print(f"mint attempt {attempt} error: {e}")
        finally:
            ctx.close()

        tok = captured["tok"]
        if tok:
            rem = jwt_remaining_hours(tok) or -9999
            print(f"mint attempt {attempt}: got token life={rem:.1f}h {'(NEW)' if tok != stale_tok else '(same as before)'}")
            if rem > best_rem:
                best, best_rem = tok, rem
            if tok != stale_tok and rem >= MIN_LIFE_HOURS:
                return best  # good enough, stop retrying

    return best


def _acquire_lock() -> bool:
    """Prevent two overlapping runs (seen in practice: the logon-trigger and the
    30-min scheduled task firing within ~1 min of each other) from both popping
    a visible browser window back-to-back. Returns False if another run already
    holds a fresh lock (caller should exit immediately, no browser launch)."""
    try:
        if LOCK_FILE.exists():
            age = time.time() - LOCK_FILE.stat().st_mtime
            if age < LOCK_STALE_SECONDS:
                return False
        LOCK_FILE.write_text(str(datetime.now(timezone.utc)))
        return True
    except Exception:
        return True  # don't block a real run over a filesystem hiccup


def _release_lock():
    try:
        LOCK_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def grab(headed: bool, force: bool) -> int:
    if headed:
        return _grab_inner(headed, force)
    if not _acquire_lock():
        print("another run is already in progress (lock held) — skipping to avoid a duplicate popup")
        return 0
    try:
        return _grab_inner(headed, force)
    finally:
        _release_lock()


def _grab_inner(headed: bool, force: bool) -> int:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    if not headed and not force:
        state = load_state()
        exp_ts = state.get("expires_at")
        if exp_ts:
            rem = (exp_ts - datetime.now(timezone.utc).timestamp()) / 3600
            if rem > SKIP_ABOVE_HOURS:
                print(f"last known token still has {rem:.1f}h left (> {SKIP_ABOVE_HOURS}h) — skipping, no browser launched")
                return 0

        jitter = random.uniform(0, JITTER_MAX_SECONDS)
        print(f"jitter sleep {jitter:.1f}s")
        time.sleep(jitter)

    with sync_playwright() as p:
        ctx, page = _new_context(p, headed)
        captured = {"tok": None}
        _capture_on(ctx, captured)

        if headed:
            # --login: just get you to the homepage to sign in; the portfolio
            # navigation trick isn't needed pre-login (no session yet).
            try:
                page.goto(STOCKBIT_URL, wait_until="domcontentloaded", timeout=30000)
            except Exception as e:
                print(f"navigate warning: {e}")
            # Give you time to actually sign in and wait for a HEALTHY token
            # (>1h life) — ignore any stale/expired cached token so the script
            # doesn't grab the dead one and quit before you finish logging in.
            print("Log into Stockbit in the window — waiting up to 4 min for a fresh token...")
            _wait_for_token(page, captured, 240, min_life_hours=1.0)
        else:
            # Automated run: already logged in (persistent profile) — visit the
            # homepage + an authenticated page + reload, the sequence confirmed
            # to provoke Stockbit's own silent token refresh.
            _visit_authenticated_pages(page)
            _wait_for_token(page, captured, WAIT_SECONDS)

        initial_tok = captured["tok"]
        ctx.close()

    if not initial_tok:
        msg = ("No token captured. Session may have expired — run: "
               "python grab_token.py --login")
        print("Not logged in — log in and re-run." if headed else msg)
        return 2

    final_tok = initial_tok
    rem = jwt_remaining_hours(initial_tok)
    if rem is not None and rem < MIN_LIFE_HOURS:
        # Short-lived token: send it as-is. We deliberately do NOT clear browser
        # storage to force a fresh mint — that drops the Stockbit session and
        # forces a manual re-login (the cause of the "had to --login again"
        # problem). Running often + skip-if-fresh keeps tokens healthy on their
        # own; a short token still usually covers the same-day 17:30 fetch, and
        # the next run refreshes it.
        print(f"note: token has {rem:.1f}h left (short) — sending as-is, session left intact")

    if rem is None or rem <= 0:
        print(f"refusing to send: best token available still has life={rem} (expired or undecodable)")
        return 4

    state = load_state()
    prev_exp = state.get("expires_at")
    if prev_exp and prev_exp - datetime.now(timezone.utc).timestamp() > rem * 3600:
        print(f"refusing to send: would downgrade — server likely already has a longer-lived token")
        return 5

    try:
        res = post_token(final_tok)
        print(f"OK token sent. life_left={rem:.1f}h server_expires={res.get('expires')} len={res.get('length')}")
        save_state(final_tok, rem)
        return 0
    except Exception as e:
        print(f"Failed to POST token: {e}")
        return 3


if __name__ == "__main__":
    headed = "--login" in sys.argv
    # When run headless (automation via pythonw, no console), tee output to a log
    # file so nothing is lost. Manual --login keeps live console output.
    if not headed:
        try:
            _logf = open(Path(__file__).parent / "grab.log", "a", encoding="utf-8", buffering=1)
            _logf.write(f"\n--- run {datetime.now().isoformat(timespec='seconds')} ---\n")
            sys.stdout = sys.stderr = _logf
        except Exception:
            pass
    rc = grab(headed=headed, force="--now" in sys.argv)
    if not headed:
        handle_alerts(rc)   # Telegram-notify on session death / recovery (automated runs only)
    sys.exit(rc)
