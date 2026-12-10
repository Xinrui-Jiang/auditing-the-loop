"""Run one method on the shots of the prompt set, a few shots at a time. A shot that raises is reported and the
others go on; running the script again resumes every unfinished shot.
Usage: python scripts/run_shots.py harness|judge [--takes 5] [--workers 4] [--out runs/main] [--shots DB-16 DB-38]"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from auditloop.config import DEFAULT_BACKEND, GENERATION_BACKENDS, PROMPT_SET_30, RUNS, TAKES_PER_SHOT
from auditloop.judge_baseline import run_shot_judge
from auditloop.loop import run_shot
from auditloop.split import assert_frozen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("method", choices=["harness", "judge"])
    ap.add_argument("--takes", type=int, default=TAKES_PER_SHOT)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--shots", nargs="*")
    ap.add_argument("--backend", default=DEFAULT_BACKEND, choices=sorted(GENERATION_BACKENDS))
    ap.add_argument("--pool", type=Path, default=RUNS / "pool", help="takes of the original prompt; s0 is the shared first take")
    a = ap.parse_args()
    out = a.out or RUNS / ("main" if a.method == "harness" else "judge")
    rows = [json.loads(l) for l in PROMPT_SET_30.open()]
    rows = [r for r in rows if not a.shots or r["shot_id"] in a.shots]
    if a.method == "harness":
        assert_frozen([r["shot_id"] for r in rows])
    run = run_shot if a.method == "harness" else run_shot_judge
    log = lambda m: print(m, flush=True)
    failed = []
    with ThreadPoolExecutor(a.workers) as pool:
        futures = {pool.submit(run, r, out, a.takes, a.pool, a.backend, log=log): r["shot_id"] for r in rows}
        for f in as_completed(futures):
            try:
                f.result()
            except Exception as e:
                failed.append(futures[f])
                log(f"[{futures[f]}] STOPPED: {type(e).__name__}: {str(e)[:400]}")
    log(f"finished {len(rows) - len(failed)} of {len(rows)} shots; stopped: {failed or 'none'}")


if __name__ == "__main__":
    main()
