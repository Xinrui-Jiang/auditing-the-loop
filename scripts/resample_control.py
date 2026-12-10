"""Control for sampling luck: does a prompt that the harness revised fail fewer items than the original prompt when
both are sampled the same number of times and every take is counted?

For each shot, the three existing takes of the original prompt and three new takes of the revised prompt are verified
against the checklist of the run the revised prompt comes from. Results in runs/r_exp/summary.json.
Usage: python scripts/resample_control.py DB-38 DB-48 ..."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from auditloop.cache import Cache
from auditloop.config import CACHE_DIR, DEFAULT_BACKEND, RUNS
from auditloop.loop import generate_with_one_retry, remove_overlay_text, verify_take
from auditloop.schemas import Checklist, Take, Trajectory

SOURCE_RUN = RUNS / "e1"  # the run of the harness whose revised prompts are sampled again
OUT = RUNS / "r_exp"
N = 3


def revised_prompt(shot_id: str) -> str | None:
    """The prompt of the round that the agent named best when that round has guidance; otherwise the latest
    round that has guidance. None when the harness never changed the prompt."""
    tr = Trajectory.model_validate_json((SOURCE_RUN / shot_id / "trajectory.json").read_text())
    rounds = [r for r in tr.rounds if r.guidance or r.framing]
    if not rounds:
        return None
    best = tr.rounds[tr.output_round]
    chosen = best if (best.guidance or best.framing) else rounds[-1]
    return chosen.prompt


def one(job: tuple[str, str, int, str | None]) -> dict:
    sid, arm, i, prompt = job
    d = OUT / sid / f"{arm}{i}"
    d.mkdir(parents=True, exist_ok=True)
    cache = Cache(CACHE_DIR)
    checklist = Checklist.model_validate_json((SOURCE_RUN / sid / "checklist.json").read_text())
    if arm == "orig":  # the existing takes of the original prompt
        src = RUNS / "pool" / sid / f"s{i}"
        (d / "take.mp4").write_bytes((src / "take.mp4").read_bytes())
        take = Take.model_validate_json((src / "take.json").read_text()).model_copy(update={"path": str(d / "take.mp4"), "round": 0})
    else:
        take = generate_with_one_retry(prompt, sid, i, d, DEFAULT_BACKEND, print)
    take, _, _ = remove_overlay_text(take, d, cache)
    sheet, _ = verify_take(take, checklist, {}, d, cache)
    blocking = [v.item_id for v in sheet.blocking()]
    print(f"{sid} {arm}{i}: blocking {blocking or 'none'}", flush=True)
    return {"shot_id": sid, "arm": arm, "i": i, "video": str(d / "take.mp4"), "blocking": blocking}


def sample(shots: list[str]) -> None:
    jobs = []
    for sid in shots:
        prompt = revised_prompt(sid)
        if prompt is None:
            raise SystemExit(f"{sid}: the harness never changed the prompt of this shot")
        (OUT / sid).mkdir(parents=True, exist_ok=True)
        (OUT / sid / "loop_prompt.txt").write_text(prompt)
        jobs += [(sid, "orig", i, None) for i in range(N)] + [(sid, "loop", i, prompt) for i in range(N)]
    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(one, jobs))
    summary = {}
    for sid in shots:
        mine = [r for r in rows if r["shot_id"] == sid]
        summary[sid] = {arm: {"passes": sum(not r["blocking"] for r in mine if r["arm"] == arm), "blocking": [len(r["blocking"]) for r in mine if r["arm"] == arm]} for arm in ("orig", "loop")}
        print(sid, summary[sid])
    (OUT / "summary.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    for arm in ("orig", "loop"):
        print(f"{arm}: {sum(s[arm]['passes'] for s in summary.values())} of {N * len(shots)} takes pass; blocking items in all takes {sum(sum(s[arm]['blocking']) for s in summary.values())}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sample(sys.argv[1:])
