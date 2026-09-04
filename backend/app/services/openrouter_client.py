"""OpenRouter API client — lightweight wrapper for AI text generation.

Model priority (cheap + quality for IDX analysis):
  Primary  : google/gemini-2.0-flash-001   ($0.10/M tokens, fast, multilingual)
  Fallback : meta-llama/llama-3.3-70b-instruct  (free tier available)
"""
import logging
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
DEFAULT_MODEL   = "google/gemini-2.5-pro"         # was gemini-2.0-flash (retiring June 2026)
FALLBACK_MODEL  = "openai/gpt-oss-120b:free"
TIMEOUT         = 30  # seconds


def chat(
    prompt: str,
    system: str = "",
    model: str = DEFAULT_MODEL,
    max_tokens: int = 800,
    temperature: float = 0.3,
) -> Optional[str]:
    """Send a chat completion request to OpenRouter.

    Returns the assistant message text, or None on failure.
    Falls back to FALLBACK_MODEL if the primary model fails.
    """
    api_key = settings.OPENROUTER_API_KEY
    if not api_key:
        logger.warning("OPENROUTER_API_KEY not set — skipping AI analysis")
        return None

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model":       model,
        "messages":    messages,
        "max_tokens":  max_tokens,
        "temperature": temperature,
    }

    headers = {
        "Authorization":  f"Bearer {api_key}",
        "HTTP-Referer":   "https://idx-signal.linuwih.fortunasn.my.id",
        "X-Title":        "IDX Signal - ARA Detector",
        "Content-Type":   "application/json",
    }

    def _request(mdl: str) -> Optional[str]:
        payload["model"] = mdl
        try:
            resp = httpx.post(
                f"{OPENROUTER_BASE}/chat/completions",
                json=payload,
                headers=headers,
                timeout=TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except httpx.HTTPStatusError as e:
            logger.error("OpenRouter HTTP error (%s): %s", mdl, e.response.text[:200])
            return None
        except Exception as e:
            logger.error("OpenRouter error (%s): %s", mdl, e)
            return None

    result = _request(model)
    if result is None and model != FALLBACK_MODEL:
        logger.info("OpenRouter: primary model failed, trying fallback %s", FALLBACK_MODEL)
        result = _request(FALLBACK_MODEL)

    return result
