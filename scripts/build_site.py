"""Build the project page (docs/site/index.html): problem, data, method with two shots take by take, calibration of
the verifier, and results against re-rolls. Only the featured shots carry videos, so the page stays small. Reads
finished runs only; makes small web copies of the takes; writes one index.html with the data inside.
Usage: python scripts/build_site.py"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import results as F  # noqa: E402

from auditloop.config import ROOT, RUNS, prompt_rows  # noqa: E402
from auditloop.schemas import Checklist, FeedbackSheet, Trajectory  # noqa: E402

SITE = ROOT / "docs/site"
FEATURED = {"problem": "DB-27", "walk": "DB-63", "branch": "SB-07"}  # the only shots whose videos go on the page
GRAPHS = ("walk", "branch")  # shown as a trajectory, with the re-rolls of the original prompt beside the harness takes
TEMPLATE = Path(__file__).parent / "site_template.html"


def web_copy(src: Path, name: str) -> str:
    dst = SITE / "videos" / name
    if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
        dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", "scale=360:-2", "-c:v", "libx264", "-crf", "29",
                        "-preset", "veryfast", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(dst)], check=True)
    return f"videos/{name}"


def evidence(v) -> str:
    lines = [e.split(": ", 1) for e in v.evidence if ": " in e]
    tools = [t for s, t in lines if s in ("tool/asr", "tool/hearing")]
    if tools and v.item_id.startswith("A1"):
        return " / ".join(tools)
    seen = [t for s, t in lines if not s.startswith("rule")]
    return seen[0] if seen else (v.evidence[0] if v.evidence else "")


def items_of(sheet: FeedbackSheet, text: dict[str, str]) -> list[dict]:
    return [{"id": v.item_id, "ask": text[v.item_id], "saw": evidence(v), "state": v.uncertainty_state} for v in sheet.blocking()]


def script_blocks(script: str, cl: Checklist) -> dict:
    """The script cut into blocks, one per requirement that quotes it. Each checklist item names the words of the
    script it rests on; quotes of the same check type that are joined by "and" or a comma form one block."""
    spans = []  # start, end, item id
    for item in cl.items:
        for quote in item.basis or []:
            at = script.find(quote)
            if at >= 0:
                spans.append([at, at + len(quote), item.id])
    spans.sort()
    blocks: list[dict] = []
    for start, end, item_id in spans:
        last = blocks[-1] if blocks else None
        same_type = last and last["ids"][0].split(".")[0] == item_id.split(".")[0]
        if last and (start < last["end"] or (same_type and script[last["end"]:start] in (" and ", ", "))):
            last["end"] = max(last["end"], end)
            if item_id not in last["ids"]:
                last["ids"].append(item_id)
        else:
            blocks.append({"start": start, "end": end, "ids": [item_id]})
    segments, at = [], 0
    for k, blk in enumerate(blocks):
        if blk["start"] > at:
            segments.append([script[at:blk["start"]], None])
        segments.append([script[blk["start"]:blk["end"]], k])
        at = blk["end"]
    if at < len(script):
        segments.append([script[at:], None])
    return {"segments": segments, "blocks": [blk["ids"] for blk in blocks]}


def shot(row: dict, group: str, run: str, pool: str, hard: bool | None) -> dict | None:
    sid, d = row["shot_id"], RUNS / run / row["shot_id"]
    if not (d / "trajectory.json").exists():
        return None
    tr = Trajectory.model_validate_json((d / "trajectory.json").read_text())
    if tr.status == "running":
        return None
    cl = Checklist.model_validate_json((d / "checklist.json").read_text())
    text = {i.id: i.text for i in cl.items}
    sheets = [FeedbackSheet.model_validate_json(Path(r.sheet_path).read_text()) for r in tr.rounds]
    status = [{v.item_id: v.status for v in s.verdicts} for s in sheets]
    rounds = []
    for r, s in zip(tr.rounds, sheets):
        parent = tr.rounds[r.branched_from] if r.branched_from is not None else None
        before = (set(parent.guidance) | {parent.framing}) if parent else set()
        path = d / "agent" / "out" / f"decision_r{r.round}.json"
        decision = json.loads(path.read_text()) if path.exists() else None
        rounds.append({
            "k": r.round, "parent": r.branched_from, "video": web_copy(Path(r.take_path), f"{run}_{sid}_r{r.round}.mp4"),
            "framing": r.framing, "framing_new": bool(r.framing) and r.framing not in before,
            "guidance": [{"text": g, "new": g not in before} for g in r.guidance], "text_removed": "remove_text" in r.repairs,
            "confirmed": any("/confirm: " in e for v in s.verdicts for e in v.evidence),
            "blocking": items_of(s, text), "warnings": sum(v.status == "fail" for v in s.verdicts) - len(s.blocking()),
            "passed": sum(v.status == "pass" for v in s.verdicts), "items": len(s.verdicts),
            "fixed": [i for i in status[r.round] if parent and status[r.branched_from].get(i) == "fail" and status[r.round][i] == "pass"],
            "broke": [i for i in status[r.round] if parent and status[r.branched_from].get(i) == "pass" and status[r.round][i] == "fail"],
            "targets": r.targets, "decision": decision and {k: decision.get(k) for k in ("action", "parent_round", "best_round", "rationale")}})
    rerolls = []
    if sid in [FEATURED[g] for g in GRAPHS]:  # the re-rolls of the original prompt, shown next to the harness takes
        for k in range(F.BUDGET):
            p = RUNS / pool / sid / f"s{k}"
            if (p / "sheet.json").exists():
                s = FeedbackSheet.model_validate_json((p / "sheet.json").read_text())
                rerolls.append({"k": k, "video": web_copy(p / "take.mp4", f"{pool}_{sid}_s{k}.mp4"), "blocking": items_of(s, text)})
    notes = [n for n in cl.conflicts]
    return {"id": sid, "group": group, "hard": hard, "prompt": row["prompt"], "script": row["prompt"].split("\n")[1], "status": tr.status,
            "script_blocks": script_blocks(row["prompt"].split("\n")[1], cl),
            "output_round": tr.output_round, "early": tr.status == "hand_off" and len(tr.rounds) < F.BUDGET, "notes": notes,
            "checklist": [{"id": i.id, "priority": i.priority, "text": i.text} for i in cl.items],
            "rounds": rounds, "rerolls": rerolls, "cost": round(sum(r.cost_usd for r in tr.rounds), 2)}


def label_stats() -> dict | None:
    """The panel against the hand labels, per family."""
    key_path, ans_path = RUNS / "labels" / "key_label_a.json", RUNS / "labels" / "answers_label_a.json"
    if not key_path.exists() or not ans_path.exists():
        return None
    key, ans = json.loads(key_path.read_text()), json.loads(ans_path.read_text())
    c = Counter()
    for tid, a in ans.items():
        sheet = FeedbackSheet.model_validate_json(Path(key[tid]["sheet"]).read_text())  # the sheets as they were when the labels were made
        status = {v.item_id: v.status for v in sheet.verdicts}
        for item, human in a["items"].items():
            if human == "unsure" or item not in status:
                continue
            f, pf, hf = item[0], status[item] == "fail", human == "fail"
            c[(f, "n")] += 1
            c[(f, "panel_fail")] += pf
            c[(f, "human_fail")] += hf
            c[(f, "both")] += pf and hf
    fam = {f: {k: c[(f, k)] for k in ("n", "panel_fail", "human_fail", "both")} for f in "ABC"}
    return {"takes": len(ans), "judgments": sum(v["n"] for v in fam.values()), "families": fam}


def set_stats(rows: dict) -> dict:
    """What the 30 shots are made of, and one shot as it is in its source and as a prompt."""
    count = lambda key: Counter(r[key] for r in rows.values()).most_common()
    ex = rows[FEATURED["walk"]]
    head, script, foot = ex["prompt"].split("\n")
    return {"n": len(rows), "source": count("source_dataset"), "emotion": count("emotion_class"), "intensity": count("native_intensity_bin"),
            "speaker": count("speaker_gender"), "sound": sum(bool(r["sfx_cue"]) for r in rows.values()),
            "example": {"id": ex["shot_id"], "source": ex["source_dataset"], "raw": ex["prompt_raw"], "head": head, "script": script, "foot": foot}}


def main() -> None:
    F.main()
    results = json.loads((RUNS / "results.json").read_text())
    rows = prompt_rows()
    shots = []
    for group, (run, pool, ids) in F.GROUPS.items():
        if group == "hw" or not isinstance(results[group], dict) or "rows" not in results[group]:  # no featured shot comes from the second generator
            continue
        hard = {r["shot_id"]: r["hard"] for r in results[group]["rows"]}
        shots += [s for s in (shot(rows[i], group, run, pool, hard.get(i)) for i in ids if i in FEATURED.values()) if s]
    run_rows = [r for g in ("test", "dev_hard", "dev_easy") for r in results[g]["rows"]]  # every shot run with the final method and Seedance
    judge = [json.loads(p.read_text()) for p in sorted((RUNS / "judge").glob("*/result.json"))]
    words = lambda rs: round(sum(rs) / len(rs)) if rs else None
    r_exp = json.loads((RUNS / "r_exp" / "summary.json").read_text())["summary"] if (RUNS / "r_exp" / "summary.json").exists() else None
    data = {"shots": shots, "featured": FEATURED, "results": results, "labels": label_stats(), "r_exp": r_exp,
            "verifiers": json.loads((ROOT / "data/verifier_comparison.json").read_text()),
            "prompt_words": {"original": words([r["prompt_words"][0] for r in run_rows]),  # the same shots as harness_final
                             "judge_final": words([len(j["rounds"][-1]["prompt"].split()) for j in judge]),
                             "judge_max": max((len(j["rounds"][-1]["prompt"].split()) for j in judge), default=None),
                             "harness_final": words([max(r["prompt_words"]) for r in run_rows]),
                             "harness_max": max((max(r["prompt_words"]) for r in run_rows), default=None)},
            "set": set_stats(rows), "framework": "img/framework.png"}
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / "index.html").write_text(TEMPLATE.read_text().replace("__DATA__", json.dumps(data).replace("</", "<\\/")))
    used = {Path(v).name for v in re.findall(r"videos/[A-Za-z0-9_.-]+[.]mp4", json.dumps(data))}
    for old_video in (SITE / "videos").glob("*.mp4"):  # copies of shots that are no longer on the page
        if old_video.name not in used:
            old_video.unlink()
    videos = list((SITE / "videos").glob("*.mp4"))
    print(f"\n{SITE / 'index.html'}: {len(shots)} shots, {len(videos)} videos, {sum(p.stat().st_size for p in videos) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
