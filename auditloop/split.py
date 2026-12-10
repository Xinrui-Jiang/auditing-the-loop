"""Development shots and test shots (data/prompts/split.json), and the freeze of the Analyser's skills.

The skills were written and corrected with the development shots in view; some of those shots are worked examples
inside the skill files. Every other shot belongs to the test set: it is run only with the skills as they were frozen."""
from __future__ import annotations

import hashlib
import json

from .config import DATA, PROMPT_SET_30, SKILLS

SPLIT = json.loads((DATA / "prompts/split.json").read_text()) if (DATA / "prompts/split.json").exists() else {"dev": []}
DEV: list[str] = SPLIT["dev"]
TEST: list[str] = [s for s in (json.loads(l)["shot_id"] for l in PROMPT_SET_30.open()) if s not in DEV]


def skills_sha256() -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in SKILLS.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        digest.update(str(path.relative_to(SKILLS)).encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def assert_frozen(shot_ids: list[str]) -> None:
    """Test shots may only be run with the skill files that were frozen."""
    if any(s in TEST for s in shot_ids) and skills_sha256() != SPLIT.get("skills_sha256"):
        raise RuntimeError("the skill files differ from the frozen version in data/prompts/split.json; test shots are not run")
