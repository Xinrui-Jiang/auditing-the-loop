"""Compare cheaper verifier models with the reference model on takes that already have two reference readings.
Each candidate reads every checklist family once at the same frame rate. Reported per candidate: the share of
items on which it agrees with the first reference reading about fail or not fail (the two reference readings
agree with each other at the rate printed first), how many of the reference's sure failures it also fails, how
many items it fails that both reference readings pass, and the cost of one reading.
Usage: python scripts/compare_verifier_models.py runs/b1 gemini-4-hydrogen gemini-3.8-flash ...
The numbers in data/verifier_comparison.json come from this script."""
from __future__ import annotations

import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from auditloop import openrouter, panel
from auditloop.cache import Cache, sha256_file
from auditloop.config import CACHE_DIR, ROOT
from auditloop.schemas import Checklist, RawVerdict, Trajectory
from auditloop.verifier_io import gemini_json_video


def takes(run: Path):
    for shot_dir in sorted(p for p in run.iterdir() if (p / "trajectory.json").exists()):
        tr = Trajectory.model_validate_json((shot_dir / "trajectory.json").read_text())
        cl = Checklist.model_validate_json((shot_dir / "checklist.json").read_text())
        for r in tr.rounds:
            raws = [RawVerdict.model_validate(x) for x in json.loads((Path(r.take_path).parent / "raw_verdicts.json").read_text())]
            ref1 = {x.item_id: x.status == "fail" for x in raws if x.source.endswith("/verifier")}
            ref2 = {x.item_id: x.status == "fail" for x in raws if x.source.endswith("/verifier2")}
            yield f"{tr.shot_id} r{r.round}", Path(r.take_path), cl, ref1, ref2


def read(model: str, video: Path, cl: Checklist) -> tuple[dict[str, bool], float]:
    """A model id with a slash is called on OpenRouter, where the model samples the frames itself."""
    sha, out, cost = sha256_file(video), {}, 0.0
    for family in "ABC":
        items = cl.family(family)
        prompt = panel.specialist_prompt(family, items, "openrouter" if "/" in model else "gemini")
        if "/" in model:
            data, obs = openrouter.chat_json_video(model, prompt, video, sha, f"{family}/{model}", Cache(CACHE_DIR))
        else:
            data, obs = gemini_json_video(model, prompt, video, sha, f"{family}/{model}", Cache(CACHE_DIR))
        out |= {v.item_id: v.status == "fail" for v in panel.parse_items(data, items, f"{family}/{model}")}
        cost += obs.cost_usd
    return out, cost


def main(run: str, models: list[str]) -> None:
    jobs = list(takes(ROOT / run))
    n = sum(len(ref1) for _, _, _, ref1, _ in jobs)
    same = sum(ref1[i] == ref2[i] for _, _, _, ref1, ref2 in jobs for i in ref1)
    print(f"{len(jobs)} takes, {n} items; the two reference readings agree on {same / n:.1%}")
    for model in models:
        def one(job):
            try:
                return read(model, job[1], job[2])
            except Exception as e:  # a failed call is left out of the counts below and reported
                traceback.print_exc()
                return f"{type(e).__name__}: {str(e)[:160]}"
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(one, jobs))
        agree = total = sure = caught = extra = both_pass = 0
        cost, failed = 0.0, []
        for (name, _, _, ref1, ref2), res in zip(jobs, results):
            if isinstance(res, str):
                failed.append(f"{name}: {res}")
                continue
            got, c = res
            cost += c
            for i in ref1:
                total += 1
                agree += got[i] == ref1[i]
                if ref1[i] and ref2[i]:
                    sure += 1
                    caught += got[i]
                if not ref1[i] and not ref2[i]:
                    both_pass += 1
                    extra += got[i]
        done = len(jobs) - len(failed)
        if not done:
            print(f"{model}: every call failed, e.g. {failed[0]}")
            continue
        print(f"{model}: agrees with the reference on {agree / total:.1%} of {total} items; catches {caught} of {sure} sure failures; "
              f"fails {extra} of {both_pass} items that both reference readings pass; ${cost / done:.3f} per reading; calls failed on {len(failed)} takes {failed[:2]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
