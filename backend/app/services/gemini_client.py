"""Gemini API client with round-robin key rotation and 429 retry."""
import logging
import threading

logger = logging.getLogger(__name__)

_key_index = 0
_lock = threading.Lock()


def get_next_gemini_key() -> str:
    """Return next Gemini API key in round-robin rotation."""
    from app.config import settings
    keys = settings.gemini_keys
    if not keys:
        raise ValueError("No Gemini API key configured")
    with _lock:
        global _key_index
        key = keys[_key_index % len(keys)]
        _key_index += 1
    return key


def call_gemini_with_rotation(model: str, contents, config=None):
    """Call Gemini generate_content, auto-retry with a different key on 429.
    Pass tools inside config=GenerateContentConfig(tools=[...]).
    _key_index advances by exactly 1 per call regardless of retry count.
    """
    from app.config import settings
    try:
        from google import genai
    except ImportError:
        raise RuntimeError("google-genai package not installed")

    keys = settings.gemini_keys
    if not keys:
        raise ValueError("No Gemini API key configured")

    # Advance global index once — retries use offset without touching _key_index again
    with _lock:
        global _key_index
        start_idx = _key_index
        _key_index += 1

    last_exc = None
    for attempt in range(len(keys)):
        key = keys[(start_idx + attempt) % len(keys)]
        try:
            client = genai.Client(api_key=key)
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
                logger.warning(f"Gemini key quota exceeded (attempt {attempt + 1}/{len(keys)}), rotating to next key...")
                last_exc = e
                continue
            raise
    raise RuntimeError(f"All {len(keys)} Gemini API key(s) exhausted") from last_exc
