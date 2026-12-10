"""Calls to OpenRouter chat completions with a video that must answer in JSON. Cached; cost from usage."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import httpx

from .cache import Cache, cache_key
from .config import CACHE_DIR, OPENROUTER_BASE, openrouter_key
from .schemas import Observation

RETRY_STATUS = (429, 500, 502, 503)
RETRIES = 3


class ChatJSONError(RuntimeError):
    """The model answered, but not with the JSON we asked for, or OpenRouter returned an error body."""


def strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


def _post(body: dict) -> dict:
    """One request with a bounded retry on rate limits and upstream errors; anything else raises."""
    for attempt in range(RETRIES):
        response = httpx.post(f"{OPENROUTER_BASE}/chat/completions", json=body, timeout=300,
                              headers={"Authorization": f"Bearer {openrouter_key()}"})
        if response.status_code in RETRY_STATUS and attempt < RETRIES - 1:
            time.sleep(8 * (attempt + 1))
            continue
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            raise ChatJSONError(f"{body['model']}: {payload['error']}")
        return payload
    raise ChatJSONError(f"{body['model']}: gave up after {RETRIES} attempts")


def _complete(body: dict, key: str, source: str, cache: Cache) -> tuple[dict, Observation]:
    """Only an answer that is complete and parses as JSON is cached, so a cut-off answer is never served again."""
    payload = cache.get(key)
    cached = payload is not None
    if payload is None:
        payload = _post(body)
    choice = payload["choices"][0]
    content = choice["message"]["content"] or ""
    if choice.get("finish_reason") == "length":
        raise ChatJSONError(f"{body['model']}: the answer was cut off at max_tokens ({source})")
    try:
        data = json.loads(strip_fences(content))
    except json.JSONDecodeError as e:
        raise ChatJSONError(f"{body['model']} answered with non-JSON text: {content[:300]!r}") from e
    if not cached:
        cache.put(key, payload)
    observation = Observation(source=source, model_id=payload["model"], request_id=payload["id"],
                              cost_usd=0.0 if cached else float(payload["usage"]["cost"]),
                              text=content, raw_path=str(cache.path(key)))
    return data, observation


def chat_json_video(model: str, prompt: str, video: Path, video_sha256: str, source: str, cache: Cache | None = None,
                    max_tokens: int = 8000) -> tuple[dict, Observation]:
    """Video + text in, JSON out. The clip goes inline with its sound. `processing: agentic` lets Gemini move through
    the clip and sample frames itself; OpenRouter offers no frame-rate setting, and the default is one frame per second."""
    part = {"type": "video_url", "video_url": {"url": "data:video/mp4;base64," + base64.b64encode(video.read_bytes()).decode(),
                                               "processing": "agentic"}}
    # Low reasoning effort keeps hidden reasoning from using up the answer budget.
    body = {"model": model, "messages": [{"role": "user", "content": [part, {"type": "text", "text": prompt}]}],
            "temperature": 0, "max_tokens": max_tokens, "reasoning": {"effort": "low"}, "usage": {"include": True}}
    return _complete(body, cache_key(model, prompt + "|agentic|low", video_sha256), source, cache or Cache(CACHE_DIR))
