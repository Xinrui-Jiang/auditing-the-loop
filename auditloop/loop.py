"""The loop for one shot: generate a take, repair what a tool can repair, verify it against the checklist, and
release it, hand the shot to a person, or let the Analyser revise the prompt."""
from __future__ import annotations

import json
from pathlib import Path

from . import analyser, panel, tools
from .cache import Cache, sha256_file
from .config import CACHE_DIR, CONFIRM_RELEASE, DEFAULT_BACKEND, REPAIR_TOOLS, VERIFIER_TRANSPORT
from .generate import GenerationError, generate
from .labels import feedback_sheet
from .report import write_report
from .schemas import Checklist, Decision, FeedbackSheet, HandOffReport, Observation, RawVerdict, Round, Status, Take, Trajectory
from .tools import Transcript
from .trajectory import TrajectoryStore

SHORT_SIDE = {"480p": 480, "720p": 720}


def verify_take(take: Take, checklist: Checklist, previous: dict[str, list[Status]], round_dir: Path, cache: Cache,
                failed_targets: dict[str, int] | None = None, targets: list[str] | None = None) -> tuple[FeedbackSheet, list[Observation]]:
    """Panel + tools -> labels."""
    video = Path(take.path)
    raws, observations = panel.verify(video, checklist, cache)
    for more_raws, more_obs in (tools.tool_verdicts(video, checklist, take.duration_s, SHORT_SIDE[take.resolution]),
                               panel.hear(video, checklist, cache)):
        raws += more_raws
        observations += more_obs
    sheet = feedback_sheet(checklist, raws, previous, take.round, take.sha256, 0.0, failed_targets, targets)
    if CONFIRM_RELEASE and VERIFIER_TRANSPORT != "gemini" and not sheet.blocking():
        more_raws, more_obs = panel.confirm(video, checklist, cache)
        raws += more_raws
        observations += more_obs
    cost = round(sum(o.cost_usd for o in observations), 6)
    sheet = feedback_sheet(checklist, raws, previous, take.round, take.sha256, cost, failed_targets, targets)
    (round_dir / "raw_verdicts.json").write_text(json.dumps([r.model_dump() for r in raws], indent=1))
    (round_dir / "observations.json").write_text(json.dumps([o.model_dump() for o in observations], indent=1))
    (round_dir / "sheet.json").write_text(sheet.model_dump_json(indent=2))
    return sheet, observations


def generate_with_one_retry(prompt: str, shot_id: str, k: int, round_dir: Path, backend: str, log) -> Take:
    """Video generation is stochastic and providers refuse some outputs after the fact (e.g. an audio
    copyright filter). One retry of the same prompt; the refusal text stays in generation_refused.json."""
    try:
        return generate(prompt, shot_id, k, round_dir, backend)
    except GenerationError as first:
        (round_dir / "generation_refused.json").write_text(json.dumps({"attempt": 1, "error": str(first)}, indent=1))
        log(f"[{shot_id}] round {k}: generation refused once, retrying the same prompt")
        return generate(prompt, shot_id, k, round_dir, backend)


def first_take(row: dict, round_dir: Path, pool: Path | None, backend: str, log) -> Take:
    """Round 0. A take of the original prompt from the shared pool is used when there is one, so that every
    method starts from the same video."""
    source = pool / row["shot_id"] / "s0" if pool else None
    if source and (source / "take.json").exists():
        take = Take.model_validate_json((source / "take.json").read_text())
        (round_dir / "take.mp4").write_bytes((source / "take.mp4").read_bytes())
        return take.model_copy(update={"path": str(round_dir / "take.mp4"), "round": 0})
    return generate_with_one_retry(row["prompt"], row["shot_id"], 0, round_dir, backend, log)


def remove_overlay_text(take: Take, round_dir: Path, cache: Cache) -> tuple[Take, float, list[str]]:
    """Repair step before verification: overlay text such as garbled subtitles is painted out, so that a take is
    not generated again for a defect a tool can fix. The untouched file stays beside it as take_raw.mp4."""
    path = Path(take.path)
    texts, obs = panel.locate_text(path, cache)
    if not texts:
        return take, obs.cost_usd, []
    raw = round_dir / "take_raw.mp4"
    if not raw.exists():
        path.rename(raw)
    changed = tools.remove_text(raw, path, texts)
    (round_dir / "text_removed.json").write_text(json.dumps({"texts": texts, "frames_changed": changed}, indent=1))
    return take.model_copy(update={"sha256": sha256_file(path)}), obs.cost_usd, ["remove_text"]


def _transcript(observations: list[Observation]) -> Transcript | None:
    asr = [o for o in observations if o.source == "tool/asr"]
    return Transcript.model_validate_json(asr[0].text) if asr else None


def run_shot(row: dict, out_root: Path, takes: int, pool: Path | None = None, backend: str = DEFAULT_BACKEND,
             cache: Cache | None = None, log=print) -> Trajectory:
    """One shot with a budget of `takes` videos. The first take always uses the prompt of the data set; after every
    verified take the Analyser decides how to revise the guidance and from which take to continue. Resumes from disk."""
    cache = cache or Cache(CACHE_DIR)
    shot_id = row["shot_id"]
    shot_dir = out_root / shot_id
    if (shot_dir / "trajectory.json").exists():
        store = TrajectoryStore.load(shot_dir)
        checklist = store.checklist()
    else:
        path = shot_dir / "checklist.json"
        checklist = Checklist.model_validate_json(path.read_text()) if path.exists() else analyser.write_checklist(row, shot_dir)
        store = TrajectoryStore.start(shot_dir, checklist)
    if store.trajectory.status != "running":
        return store.trajectory
    agent_dir = analyser.prepare(row, shot_dir)
    (agent_dir / "checklist.json").write_text(checklist.model_dump_json(indent=2))
    decision = _pending_decision(agent_dir, len(store.trajectory.rounds))
    for k in range(len(store.trajectory.rounds), takes):
        round_dir = store.round_dir(k)
        if k == 0:
            action, parent, guidance, rationale, targets, framing = "original", None, [], "", [], None
            take = first_take(row, round_dir, pool, backend, log)
        else:
            if decision is None:
                raise RuntimeError(f"{shot_id}: no decision on disk for round {k - 1}; remove rounds/{k - 1} and run again")
            action, parent, guidance, rationale, targets = decision.action, decision.parent_round, decision.guidance, decision.rationale, decision.targets
            framing = decision.framing
            try:
                take = generate_with_one_retry(analyser.compose_prompt(row["prompt"], guidance, framing), shot_id, k, round_dir, backend, log)
            except GenerationError as e:
                return hand_off(store, checklist, shot_dir, out_root, decision, f"the backend refused round {k} twice ({e})", log)
        take, repair_cost, repairs = remove_overlay_text(take, round_dir, cache) if REPAIR_TOOLS else (take, 0.0, [])
        sheet, observations = verify_take(take, checklist, store.previous_statuses(), round_dir, cache, store.failed_targets(),
                                          targets if action == "revise" else [])
        store.append(Round(round=k, prompt=analyser.compose_prompt(row["prompt"], guidance, framing), branched_from=parent, rationale=rationale,
                           targets=targets, take_path=take.path, sheet_path=str(round_dir / "sheet.json"),
                           cost_usd=round(take.cost_usd + sheet.cost_usd + repair_cost, 6), action=action, guidance=guidance, framing=framing,
                           repairs=repairs))
        raws = [RawVerdict.model_validate(r) for r in json.loads((round_dir / "raw_verdicts.json").read_text())]
        analyser.prepare_round(agent_dir, k, Path(take.path), sheet, raws, guidance, _transcript(observations), framing,
                                    next((o.text for o in observations if o.source == "tool/face"), None))
        blocking = sheet.blocking()
        log(f"[{shot_id}] round {k} ({action}{'' if parent is None else f' from {parent}'}): blocking = {[v.item_id for v in blocking] or 'none'}")
        if not blocking:
            store.finish("output", k)
            write_report(shot_dir, store.trajectory, checklist, store.sheets(), out_root.parent)
            return store.trajectory
        left = takes - (k + 1)
        if left and len(sheet.unfixable()) == len(blocking):
            # Every blocking item failed two revisions that aimed at it: no further take is spent on this shot.
            decision = analyser.decide(agent_dir, shot_id, k, 0, store.trajectory, store.sheets(), out_root)
            return hand_off(store, checklist, shot_dir, out_root, decision, "every blocking item failed two revisions that aimed at it", log)
        decision = analyser.decide(agent_dir, shot_id, k, left, store.trajectory, store.sheets(), out_root)
        log(f"[{shot_id}] agent after round {k}: {decision.action} from round {decision.parent_round}; targets {decision.targets}")
    return hand_off(store, checklist, shot_dir, out_root, decision, f"no take left of {takes}", log)


def hand_off(store: TrajectoryStore, checklist: Checklist, shot_dir: Path, out_root: Path, decision: Decision, why: str, log) -> Trajectory:
    """No release: the take that the agent named as the best goes to a person, with the open items."""
    best = decision.best_round
    store.finish("hand_off", best)
    report = HandOffReport(shot_id=checklist.shot_id, best_round=best, reason=f"{why}; the agent names round {best} as the best: {decision.rationale}",
                           open_item_ids=[v.item_id for v in store.sheets()[best].blocking()], trajectory_path=str(shot_dir / "trajectory.json"))
    (shot_dir / "handoff.json").write_text(report.model_dump_json(indent=2))
    write_report(shot_dir, store.trajectory, checklist, store.sheets(), out_root.parent)
    log(f"[{checklist.shot_id}] hand-off ({why}): best round {best}; open {report.open_item_ids}")
    return store.trajectory


def _pending_decision(agent_dir: Path, rounds_done: int) -> Decision | None:
    """The decision written after the last recorded round, when a run stopped before generating from it."""
    path = agent_dir / "out" / f"decision_r{rounds_done - 1}.json"
    if rounds_done == 0 or not path.exists():
        return None
    return Decision.model_validate_json(path.read_text())

