"""Fixed settings: paths, model ids, prices, loop constants."""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PROMPT_SET_30 = DATA / "prompts/prompt_set_v2_30.jsonl"
RUNS = ROOT / "runs"
CACHE_DIR = RUNS / "_cache"

OPENROUTER_BASE = "https://openrouter.ai/api/v1"


class Backend(BaseModel):
    model: str
    usd_per_second: dict[str, float]  # by resolution, audio on; prices as read on the dates given below
    durations: tuple[int, int]  # inclusive range in seconds
    transport: str = "openrouter"  # or "fal"


GENERATION_BACKENDS: dict[str, Backend] = {
    "seedance-2.0": Backend(
        model="bytedance/seedance-2.0",
        usd_per_second={"480p": 0.067256, "720p": 0.1512},  # OpenRouter, 2026-11-07
        durations=(4, 15),
    ),
    "seedance-2.0-fast": Backend(
        model="bytedance/seedance-2.0-fast",
        usd_per_second={"480p": 0.0538048, "720p": 0.12096},  # OpenRouter, 2026-12-06
        durations=(4, 15),
    ),
    "seedance-2.0-mini": Backend(
        model="bytedance/seedance-2.0-mini",
        usd_per_second={"480p": 0.033628, "720p": 0.0756},  # OpenRouter, 2026-12-06
        durations=(4, 15),
    ),
    "happywan": Backend(
        model="alibaba/happywan",
        usd_per_second={"480p": 0.05, "720p": 0.10, "1080p": 0.20},  # OpenRouter, 2026-12-08; audio on
        durations=(2, 45),
    ),
    "seedance-2.0-mini-fal": Backend(
        model="bytedance/seedance-2.0/mini/text-to-video",
        usd_per_second={"480p": 0.0721, "720p": 0.1547},  # fal, 2026-12-09
        durations=(4, 15),
        transport="fal",
    ),
    "happywan-fal": Backend(
        model="alibaba/happy-wan/text-to-video",
        # fal, 2026-12-08, launch price: half of the list price of 0.05 / 0.10 / 0.20
        usd_per_second={"480p": 0.025, "720p": 0.05, "1080p": 0.10},
        durations=(2, 45),
        transport="fal",
    ),
}
DEFAULT_BACKEND = "seedance-2.0-mini"
DURATION_S = 8
RESOLUTION = "480p"
ASPECT_RATIO = "9:16"
TAKES_PER_SHOT = 5  # videos per shot for every method, the first take included

ANALYSER_MODEL = "claude-opus-5-5"  # the Analyser runs as a headless Claude Code agent on the local login
SKILLS = ROOT / ".claude/skills"
# The verifier: one Gemini model for every checklist family, reachable two ways. "openrouter": the model samples the
# frames itself. "gemini": Google's API, the clip at 10 frames per second with its sound; about 2.5 times the price.
# The two readings of every take use VERIFIER_TRANSPORT. With CONFIRM_RELEASE, a take that has no blocking item is
# read once more on Google's API, and the three readings count as votes.
VERIFIER_TRANSPORT = "openrouter"
VERIFIER_MODELS = {"gemini": "gemini-4-carbon", "openrouter": "google/gemini-4-carbon"}
VERIFIER_MODEL = VERIFIER_MODELS[VERIFIER_TRANSPORT]
CONFIRM_RELEASE = True
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_USD_PER_M = {  # Google price list, 2026-12-07; output includes thinking tokens
    "gemini-4-carbon": {"input": 4.0, "cached": 0.2, "output": 20.0},
    "gemini-4-neon": {"input": 3.0, "cached": 0.15, "output": 15.0},
    "gemini-4-hydrogen": {"input": 1.5, "cached": 0.075, "output": 7.5},
    "gemini-3.8-flash": {"input": 0.75, "cached": 0.075, "output": 3.75},
    "gemini-3.5-flash-lite": {"input": 0.30, "cached": 0.03, "output": 2.50},
    "gemini-3.1-flash-lite": {"input": 0.25, "cached": 0.025, "output": 1.50},
}
FACE_TOOL = True  # a facial expression model measures the take; the acting verifier gets the numbers as evidence
REPAIR_TOOLS = True  # paint out overlay text (garbled subtitles) before a take is verified
PANEL_RUNS = 2  # readings per checklist family and take; the second reading gets the items in reverse order


def gemini_key() -> str:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set in .env")
    return key


def fal_key() -> str:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("FAL_KEY")
    if not key:
        raise RuntimeError("FAL_KEY is not set in .env")
    return key


def openrouter_key() -> str:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is not set; copy .env.example to .env and fill it in")
    return key


def prompt_rows(prompt_set: Path = PROMPT_SET_30) -> dict[str, dict]:
    """The rows of a prompt set by shot id."""
    return {row["shot_id"]: row for row in map(json.loads, prompt_set.open())}
