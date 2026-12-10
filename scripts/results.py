"""Result tables: the harness against plain re-rolls of the original prompt at equal video count.
Reads finished runs only; no model call. Writes runs/results.json and prints the tables.

Groups:
  test      the 15 test shots: runs/final (harness) and runs/pool_final (re-rolls)
  dev_hard  the 5 hard development shots: runs/e2 and runs/pool_e2
  dev_easy  the other 10 development shots: runs/e3 and runs/pool_e3
  hw        5 test shots with HappyWan as the generator and the same frozen checklists: runs/hw5 and runs/pool_hw5

A shot is hard when none of the first three takes of the original prompt passes, and easy otherwise. Because
this label uses takes of the re-roll arm, the fair comparisons are "all shots" and "shots whose first take fails":
take 1 is shared by both arms.
Usage: python scripts/results.py"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from auditloop.config import GEMINI_USD_PER_M, RUNS
from auditloop.schemas import FeedbackSheet, Trajectory
from auditloop.split import DEV, TEST
from auditloop.verifier_io import usage_cost

HW_SHOTS = ["DB-33", "DB-27", "DB-52", "DB-61", "FB-12"]  # test shots run again with a second generator (HappyWan)
DEV_HARD = ["SB-07", "DB-43", "DB-48", "DB-16", "DB-38"]
GROUPS = {"test": ("final", "pool_final", TEST), "dev_hard": ("e2", "pool_e2", DEV_HARD),
          "dev_easy": ("e3", "pool_e3", [s for s in DEV if s not in DEV_HARD]), "hw": ("hw5", "pool_hw5", HW_SHOTS)}
RAW_POOL = {"test": "pool", "dev_hard": "pool", "dev_easy": "pool", "hw": "pool_hw"}  # where the takes of the original prompt were generated
BUDGET = 5


def sheet(path: Path) -> FeedbackSheet:
    return FeedbackSheet.model_validate_json(path.read_text())


# A few takes were generated through fal and read through Google's API, at other prices. They are priced like every
# other Seedance take and reading, so that all costs follow one price list.
SEEDANCE_TAKE_USD = 0.282695
STANDARD_READING_USD = {"A/verifier": 0.029, "A/verifier2": 0.029, "B/verifier": 0.0215, "B/verifier2": 0.0215,
                        "C/verifier": 0.0148, "C/verifier2": 0.0148, "tool/hearing": 0.0034, "tool/locate_text": 0.003}
MAX_STEP_S = 600  # a longer pause between two steps of a shot is an interrupted run, not work


def by_fal(folder: Path) -> bool:
    job = folder / "job.json"
    return job.exists() and "fal.run" in job.read_text() and "seedance" in job.read_text()


def verification_cost(sheet_path: Path) -> float:
    """What the readings of one take cost when none comes from the cache. A cache hit is recorded as 0 in the run,
    and the first take of every shot had been read before the run; the stored answers still hold their usage."""
    total = 0.0
    for o in json.loads((sheet_path.parent / "observations.json").read_text()):
        cost, raw = o["cost_usd"], o.get("raw_path")
        if raw and Path(raw).exists():
            payload = json.loads(Path(raw).read_text())
            usage = payload.get("usage") or {}
            if "cost" in usage:
                cost = float(usage["cost"])
            elif "total_input_tokens" in usage:
                model = payload["model"] if payload["model"] in GEMINI_USD_PER_M else payload["model"].split("/")[-1]
                cost = STANDARD_READING_USD.get(o["source"], usage_cost(model, usage))  # the third reading keeps its own price
        total += cost
    return total


def loop_seconds(shot_dir: Path, raw_s0: Path, calls: list[dict]) -> int | None:
    """Wall-clock time of the harness on one shot: writing the checklist, generating the first take, then everything
    from the first take to the last sheet or decision. Shots ran several at a time, so this is the time in our setup."""
    first = shot_dir / "rounds" / "0" / "take.mp4"
    ends = [q.stat().st_mtime for pat in ("rounds/*/sheet.json", "agent/out/decision_r*.json", "handoff.json") for q in shot_dir.glob(pat)]
    if not first.exists() or not ends:
        return None
    checklist = calls[0]["duration_ms"] / 1000 if calls and "checklist" in calls[0]["message"][:400].lower() else 0
    gen0 = json.loads((raw_s0 / "take.json").read_text()).get("latency_s", 0) if (raw_s0 / "take.json").exists() else 0
    steps = sorted([first.stat().st_mtime] + ends + [q.stat().st_mtime for q in shot_dir.glob("rounds/*/take.mp4")])
    return round(checklist + gen0 + sum(min(b - a, MAX_STEP_S) for a, b in zip(steps, steps[1:])))


def reroll_to_stop(raw: Path, verified: Path, sid: str, n: int) -> tuple[float, int]:
    """Cost and time of re-rolling one after another until the first passing take (n takes)."""
    cost = seconds = 0.0
    for k in range(n):
        take = json.loads((raw / sid / f"s{k}" / "take.json").read_text()) if (raw / sid / f"s{k}" / "take.json").exists() else {}
        d = verified / sid / f"s{k}"
        cost += (SEEDANCE_TAKE_USD if by_fal(raw / sid / f"s{k}") else take.get("cost_usd", 0)) + verification_cost(d / "sheet.json")
        seconds += take.get("latency_s", 0) + max(0.0, (d / "sheet.json").stat().st_mtime - (d / "take.mp4").stat().st_mtime)
    return round(cost, 2), round(seconds)


def families(verdicts) -> dict[str, int]:
    c = Counter(v.item_id[0] for v in verdicts)
    return {f: c[f] for f in "ABC"}


def shot_row(run: str, pool: str, sid: str, raw_pool: str = "pool") -> dict | None:
    path = RUNS / run / sid / "trajectory.json"
    if not path.exists():
        return None
    tr = Trajectory.model_validate_json(path.read_text())
    if tr.status == "running":
        return None
    sheets = [sheet(Path(r.sheet_path)) for r in tr.rounds]
    status = [{v.item_id: v.status for v in s.verdicts} for s in sheets]
    rerolls = []
    for k in range(BUDGET):
        p = RUNS / pool / sid / f"s{k}" / "sheet.json"
        if not p.exists():
            break
        rerolls.append(sheet(p))
    targets = repaired = passing = broken = 0
    aimed = []  # one entry per item a revision aimed at: the check type, and whether the next take passes it
    for r in tr.rounds:
        if r.branched_from is None:
            continue
        was, now = status[r.branched_from], status[r.round]
        aimed += [[t.split(".")[0], now.get(t) == "pass"] for t in r.targets]
        targets += len(r.targets)
        repaired += sum(now.get(t) == "pass" for t in r.targets)
        passing += sum(s == "pass" for s in was.values())
        broken += sum(was[i] == "pass" and now.get(i) == "fail" for i in was)
    calls = [json.loads(l) for l in (RUNS / run / sid / "agent" / "calls.jsonl").read_text().splitlines()] if (RUNS / run / sid / "agent" / "calls.jsonl").exists() else []
    reroll_counts = [len(s.blocking()) for s in rerolls]
    to_stop = next((k + 1 for k, c in enumerate(reroll_counts) if c == 0), len(reroll_counts))
    reroll_cost, reroll_seconds = reroll_to_stop(RUNS / raw_pool, RUNS / pool, sid, to_stop)
    best = min(range(len(rerolls)), key=lambda k: reroll_counts[k]) if rerolls else None
    return {
        "shot_id": sid, "status": tr.status, "output_round": tr.output_round,
        "loop_blocking": [len(s.blocking()) for s in sheets],
        "loop_first_pass": tr.output_round + 1 if tr.status == "output" else None,
        "loop_takes": len(tr.rounds), "early_hand_off": tr.status == "hand_off" and len(tr.rounds) < BUDGET,
        "reroll_blocking": reroll_counts,
        "reroll_first_pass": next((k + 1 for k, c in enumerate(reroll_counts) if c == 0), None),
        "reroll_complete": 0 in reroll_counts or len(reroll_counts) >= BUDGET,  # false when the re-rolls were cut off before five takes
        "hard": False if 0 in reroll_counts[:3] else (True if len(reroll_counts) >= 3 else None),
        "first_take_families": families(sheets[0].blocking()),
        "loop_output_families": families(sheets[tr.output_round].blocking()),
        "reroll_best_families": families(rerolls[best].blocking()) if rerolls else None,
        "open_items": [v.item_id for v in sheets[tr.output_round].blocking()],
        "targets": targets, "repaired": repaired, "passing_before": passing, "broken": broken, "aimed": aimed,
        "prompt_words": [len(r.prompt.split()) for r in tr.rounds], "framing_used": any(r.framing for r in tr.rounds),
        "parents": [r.branched_from for r in tr.rounds if r.branched_from is not None],
        "text_removed": sum(bool(r.repairs) for r in tr.rounds),
        "cost_usd": round(sum((SEEDANCE_TAKE_USD if by_fal(Path(r.sheet_path).parent) else r.cost_usd - s.cost_usd) + verification_cost(Path(r.sheet_path))
                              for r, s in zip(tr.rounds, sheets)), 2),
        "reroll_takes_to_stop": to_stop, "reroll_cost_usd": reroll_cost, "reroll_seconds": reroll_seconds,
        "loop_seconds": loop_seconds(RUNS / run / sid, RUNS / raw_pool / sid / "s0", calls),
        "agent_output_tokens": sum(u.get("outputTokens", 0) for c in calls for u in c["usage"].values()),
    }


def summary(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        return {"shots": 0}
    within = lambda key, k: sum(r[key] is not None and r[key] <= k for r in rows)
    fam = lambda key: {f: sum(r[key][f] for r in rows if r[key]) for f in "ABC"}
    t, p = sum(r["targets"] for r in rows), sum(r["passing_before"] for r in rows)
    by_check: dict[str, list[int]] = {}
    for r in rows:
        for check, ok in r["aimed"]:
            c = by_check.setdefault(check, [0, 0])
            c[0] += ok
            c[1] += 1
    handed = [r for r in rows if r["status"] == "hand_off"]
    return {
        "shots": n,
        "loop_released_within": {k: within("loop_first_pass", k) for k in range(1, BUDGET + 1)},
        "reroll_passed_within": {k: within("reroll_first_pass", k) for k in range(1, BUDGET + 1)},
        "reroll_takes_available": min(len(r["reroll_blocking"]) for r in rows),
        "loop_takes_mean": round(sum(r["loop_takes"] for r in rows) / n, 2),
        "loop_takes_total": sum(r["loop_takes"] for r in rows), "reroll_takes_to_stop_total": sum(r["reroll_takes_to_stop"] for r in rows),
        "early_hand_offs": sum(r["early_hand_off"] for r in rows),
        "blocking_first_take": fam("first_take_families"), "blocking_loop_output": fam("loop_output_families"), "blocking_best_reroll": fam("reroll_best_families"),
        "targets": t, "repaired": sum(r["repaired"] for r in rows), "passing_before": p, "broken": sum(r["broken"] for r in rows),
        "cost_per_shot": round(sum(r["cost_usd"] for r in rows) / n, 2),
        "reroll_cost_per_shot": round(sum(r["reroll_cost_usd"] for r in rows) / n, 2),
        "loop_released": within("loop_first_pass", BUDGET), "reroll_passed": within("reroll_first_pass", BUDGET),
        "loop_minutes_per_shot": round(sum(r["loop_seconds"] or 0 for r in rows) / n / 60, 1),
        "reroll_minutes_per_shot": round(sum(r["reroll_seconds"] for r in rows) / n / 60, 1),
        "reroll_takes_mean": round(sum(r["reroll_takes_to_stop"] for r in rows) / n, 2),
        "agent_output_tokens_per_shot": round(sum(r["agent_output_tokens"] for r in rows) / n),
        "repair_by_check": dict(sorted(by_check.items())),  # check type -> [repaired, aimed at]
        "hand_offs": len(handed), "open_by_check": dict(sorted(Counter(i.split(".")[0] for r in handed for i in r["open_items"]).items())),
        "earlier_parent_chosen": sum(1 for r in rows for i, parent in enumerate(r["parents"]) if parent != i),
        "revisions": sum(len(r["parents"]) for r in rows),
    }


def main() -> None:
    out = {}
    for name, (run, pool, shots) in GROUPS.items():
        rows = [r for r in (shot_row(run, pool, s, RAW_POOL[name]) for s in shots) if r]
        parts = {"all": rows}
        if name == "test":
            parts["hard"] = [r for r in rows if r["hard"]]
            parts["easy"] = [r for r in rows if r["hard"] is False]
            # Take 1 is the same video for both arms, so this group does not depend on either arm's later takes.
            parts["first_fails"] = [r for r in rows if r["loop_blocking"][0] > 0]
        out[name] = {"rows": rows, **{k: summary(v) for k, v in parts.items()}}
        print(f"\n== {name}: {len(rows)} of {len(shots)} shots finished")
        for r in rows:
            print(f"  {r['shot_id']}: {'hard' if r['hard'] else 'easy' if r['hard'] is False else '?':4} | loop {r['loop_blocking']} -> "
                  f"{'released at take ' + str(r['loop_first_pass']) if r['loop_first_pass'] else 'handed off, open ' + str(r['open_items'])} | re-rolls {r['reroll_blocking']} "
                  f"-> {'first pass at take ' + str(r['reroll_first_pass']) if r['reroll_first_pass'] else 'no pass'}")
        for part in [k for k in out[name] if k != "rows"]:
            print(f"  [{part}] " + json.dumps(out[name][part]))
    # All shots run with the final method and Seedance. A shot counts when both arms are finished.
    done = lambda rows: [r for r in rows if r["reroll_complete"]]
    every = [r for g in ("test", "dev_hard", "dev_easy") for r in done(out[g]["rows"])]
    cut_off = sorted(set(TEST + DEV) - {r["shot_id"] for r in every})
    out["overall"] = {"cut_off": cut_off, **summary(every)}
    out["dev"] = summary(done(out["dev_hard"]["rows"]) + done(out["dev_easy"]["rows"]))
    out["first_take"] = {"passes": summary([r for r in every if r["loop_blocking"][0] == 0]), "fails": summary([r for r in every if r["loop_blocking"][0] > 0])}
    keys = ("shots", "loop_released", "reroll_passed", "cost_per_shot", "reroll_cost_per_shot", "loop_takes_mean", "reroll_takes_mean", "loop_minutes_per_shot", "reroll_minutes_per_shot")
    print("\n== headline numbers")
    for label, s in (("all shots run", out["overall"]), ("test set", out["test"]["all"])):
        print(f"  {label}: " + json.dumps({k: s[k] for k in keys}))
    if out.get("hw", {}).get("rows"):  # the same shots under the two generators, side by side
        per_shot = ("loop_blocking", "loop_first_pass", "reroll_blocking", "reroll_first_pass", "status", "loop_takes", "cost_usd")
        first = {r["shot_id"]: r for r in out["test"]["rows"]}
        out["hw"]["versus"] = [{"shot_id": r["shot_id"], "seedance": {k: first[r["shot_id"]][k] for k in per_shot}, "happywan": {k: r[k] for k in per_shot}}
                               for r in out["hw"]["rows"]]
        same = [first[r["shot_id"]] for r in out["hw"]["rows"]]
        out["hw"]["compare"] = {"seedance": summary(same), "happywan": summary(out["hw"]["rows"])}  # the same shots, one row per generator
        print("\n== the same shots, Seedance 2.0 mini against HappyWan")
        for g, s in out["hw"]["compare"].items():
            print(f"  {g}: " + json.dumps({k: s[k] for k in keys}))
        for v in out["hw"]["versus"]:
            for g in ("seedance", "happywan"):
                x = v[g]
                print(f"  {v['shot_id']} {g:9}: harness {x['loop_blocking']} -> {'released at take ' + str(x['loop_first_pass']) if x['loop_first_pass'] else 'handed off'}"
                      f" | re-rolls {x['reroll_blocking']} -> {'pass at take ' + str(x['reroll_first_pass']) if x['reroll_first_pass'] else 'no pass'}")
    (RUNS / "results.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
