"""How a verifier call reaches the model: one clip and one prompt in, JSON out.

Two transports, chosen by config.VERIFIER_TRANSPORT:
  gemini      Google's Interactions API. The clip goes inline at VERIFIER_FPS frames per second with its sound.
  openrouter  OpenRouter chat completions. No frame-rate setting exists there; the model samples frames itself."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import httpx

from . import openrouter
from .cache import Cache, cache_key
from .config import CACHE_DIR, GEMINI_BASE, GEMINI_USD_PER_M, VERIFIER_MODELS, VERIFIER_TRANSPORT, gemini_key
from .openrouter import ChatJSONError, strip_fences
from .schemas import Observation
from .tools import VERIFIER_FPS

RETRY_STATUS = (429, 500, 502, 503)
RETRIES = 5


def _post(body: dict) -> dict:
    for attempt in range(RETRIES):
        try:
            response = httpx.post(f"{GEMINI_BASE}/interactions", json=body, timeout=300,
                                  headers={"x-goog-api-key": gemini_key(), "Content-Type": "application/json"})
        except httpx.TransportError:  # a dropped connection or a read timeout: the request is sent again
            if attempt == RETRIES - 1:
                raise
            time.sleep(8 * (attempt + 1))
            continue
        if response.status_code in RETRY_STATUS and attempt < RETRIES - 1:
            time.sleep(8 * (attempt + 1))
            continue
        if response.status_code != 200:
            raise ChatJSONError(f"{body['model']}: HTTP {response.status_code}: {response.text[:300]}")
        return response.json()
    raise ChatJSONError(f"{body['model']}: gave up after {RETRIES} attempts")


def usage_cost(model: str, usage: dict) -> float:
    price = GEMINI_USD_PER_M[model]
    cached = usage.get("total_cached_tokens", 0)
    fresh = usage["total_input_tokens"] - cached
    out = usage["total_output_tokens"] + usage.get("total_thought_tokens", 0)
    return (fresh * price["input"] + cached * price["cached"] + out * price["output"]) / 1e6


def gemini_json_video(model: str, prompt: str, video: Path, video_sha256: str, source: str, cache: Cache) -> tuple[dict, Observation]:
    key = cache_key(model, f"{prompt}|native|fps{VERIFIER_FPS}|low", video_sha256)
    payload = cache.get(key)
    cached = payload is not None
    if payload is None:
        part = {"type": "video", "data": base64.b64encode(video.read_bytes()).decode(), "mime_type": "video/mp4",
                "processing": {"type": "static", "fps": VERIFIER_FPS}}
        payload = _post({"model": model, "input": [part, {"type": "text", "text": prompt}],
                         "generation_config": {"thinking_level": "low", "temperature": 0}})
    content = " ".join(c.get("text", "") for s in payload.get("steps", []) if s.get("type") == "model_output"
                       for c in (s.get("content") or []) if isinstance(c, dict) and c.get("type") == "text")
    if payload.get("status") != "completed":
        raise ChatJSONError(f"{model}: interaction ended with status {payload.get('status')} ({source})")
    try:
        data = json.loads(strip_fences(content))
    except json.JSONDecodeError as e:
        raise ChatJSONError(f"{model} answered with non-JSON text: {content[:300]!r}") from e
    if not cached:  # only a complete answer that parses is kept
        cache.put(key, payload)
    return data, Observation(source=source, model_id=payload["model"], request_id=payload["id"],
                             cost_usd=0.0 if cached else usage_cost(model, payload["usage"]), text=content, raw_path=str(cache.path(key)))


def ask_video(prompt: str, video: Path, video_sha256: str, source: str, cache: Cache | None = None,
              transport: str = VERIFIER_TRANSPORT) -> tuple[dict, Observation]:
    """One verifier call on the given transport."""
    cache = cache or Cache(CACHE_DIR)
    if transport == "gemini":
        return gemini_json_video(VERIFIER_MODELS[transport], prompt, video, video_sha256, source, cache)
    return openrouter.chat_json_video(VERIFIER_MODELS[transport], prompt, video, video_sha256, source, cache)
