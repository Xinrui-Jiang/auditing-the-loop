"""Baseline for comparison: a rewrite loop with one judge.

It uses the same two models as the harness and none of its structure: no checklist, no verifier families, no
tools, no labels, no trajectory, no skills. The verifier model watches the take beside the original prompt, says
whether the take can be released, and lists what is wrong. The Analyser model, in one call without tools or
memory, rewrites the latest prompt from that list. The output is the accepted take, or the last take."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .analyser import CALL_TIMEOUT_S, AgentError, clean_env
from .cache import Cache
from .config import ANALYSER_MODEL, CACHE_DIR, DEFAULT_BACKEND
from .generate import GenerationError
from .loop import first_take, generate_with_one_retry
from .openrouter import ChatJSONError
from .verifier_io import ask_video

JUDGE = """One take of a short-drama shot is attached with its sound. It was generated from the prompt below.
Watch the whole take and decide whether it can be released as it is.

PROMPT
{prompt}

Answer with JSON only: {{"acceptable": true or false, "problems": ["one sentence per problem"]}}
An acceptable take has an empty list."""

REWRITE = """A video model made a take from the current prompt. A reviewer found the problems listed below.
Rewrite the current prompt so that the next take fixes them. Keep the story, the setting and the spoken line of
the original prompt. Answer with the new prompt only.

ORIGINAL PROMPT
{original}

CURRENT PROMPT
{current}

PROBLEMS
{problems}"""


def judge(video: Path, sha: str, original: str, cache: Cache) -> tuple[bool, list[str], float]:
    data, obs = ask_video(JUDGE.format(prompt=original), video, sha, "judge", cache)
    ok, problems = data.get("acceptable"), data.get("problems")
    if not isinstance(ok, bool) or not isinstance(problems, list) or not all(isinstance(p, str) for p in problems):
        raise ChatJSONError(f"judge answered in the wrong shape: {str(data)[:300]}")
    return ok, problems, obs.cost_usd


def rewrite(original: str, current: str, problems: list[str], cwd: Path) -> str:
    """One model call: no tools, no session, no skills."""
    message = REWRITE.format(original=original, current=current, problems="\n".join(f"- {p}" for p in problems))
    cmd = ["claude", "-p", message, "--output-format", "json", "--model", ANALYSER_MODEL, "--strict-mcp-config",
           "--setting-sources", "project", "--tools", "", "--no-session-persistence",
           "--system-prompt", "You rewrite prompts for a video generation model."]
    proc = subprocess.run(cmd, cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=CALL_TIMEOUT_S)
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise AgentError(f"claude -p gave no JSON (exit {proc.returncode}): {proc.stdout[:300]} {proc.stderr[:300]}") from e
    text = str(result.get("result") or "").strip()
    if proc.returncode != 0 or result.get("is_error") or not text:
        raise AgentError(f"rewrite call failed (exit {proc.returncode}): {text[:300]}")
    return text


def run_shot_judge(row: dict, out_root: Path, takes: int, pool: Path | None = None, backend: str = DEFAULT_BACKEND,
                   cache: Cache | None = None, log=print) -> dict:
    """One shot with a budget of `takes` videos. Round 0 is the pool take of the original prompt. Resumes from disk."""
    cache = cache or Cache(CACHE_DIR)
    shot_id, shot_dir = row["shot_id"], out_root / row["shot_id"]
    result_path = shot_dir / "result.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    prompt, rounds = row["prompt"], []
    for k in range(takes):
        round_dir = shot_dir / f"r{k}"
        round_dir.mkdir(parents=True, exist_ok=True)
        if k > 0:  # the rewritten prompt is kept on disk, so a resumed run generates from the same text
            path = round_dir / "prompt.txt"
            if not path.exists():
                path.write_text(rewrite(row["prompt"], prompt, rounds[-1]["problems"], shot_dir))
            prompt = path.read_text()
        try:
            take = first_take(row, round_dir, pool, backend, log) if k == 0 else generate_with_one_retry(prompt, shot_id, k, round_dir, backend, log)
        except GenerationError as e:  # refused twice: the loop ends and the previous take is the output
            log(f"[{shot_id}] judge round {k}: the backend refused twice ({e})")
            break
        ok, problems, judge_cost = judge(Path(take.path), take.sha256, row["prompt"], cache)
        rounds.append({"round": k, "prompt": prompt, "take_path": take.path, "acceptable": ok, "problems": problems,
                       "cost_usd": round(take.cost_usd + judge_cost, 6)})
        log(f"[{shot_id}] judge round {k}: {'acceptable' if ok else f'{len(problems)} problems'}")
        if ok:
            break
    if not rounds:
        raise GenerationError(f"{shot_id}: no take was produced")
    last = rounds[-1]
    result = {"shot_id": shot_id, "status": "accepted" if last["acceptable"] else "budget", "output_round": last["round"], "rounds": rounds}
    result_path.write_text(json.dumps(result, indent=1))
    return result
