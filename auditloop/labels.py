"""Label aggregation: the verifier's answers and the tools' answers -> one Verdict per item with the three labels.
No model-reported confidence takes part."""
from __future__ import annotations

from pathlib import Path

import yaml

from .schemas import Checklist, ChecklistItem, FeedbackSheet, Fixability, RawVerdict, Severity, Signals, Status, UncertaintyState, Verdict

FIXABILITY_PRIOR: dict[str, Fixability] = yaml.safe_load((Path(__file__).parent / "fixability_prior.yaml").read_text())
TOOL_DECIDES = {"A1", "B6"}  # the tool's answer is the status; the verifier only adds agreement
BACKEND_LIMITED_AFTER = 2  # failed targeted revisions before an item counts as backend-limited
# Brief morphing of a limb or an object (B2) and lip sync (B5) are reported, never blocking: in 15 hand-labelled
# takes none of 12 such failures was confirmed.
WARN_ONLY = {"B2", "B5"}


def _intensity_status(item: ChecklistItem, run: RawVerdict) -> tuple[Status | None, float | None]:
    """C2: the mean of the two reported intensities decides."""
    readings = [x for x in (run.face_intensity, run.voice_intensity) if x is not None]
    if item.check_id != "C2" or not readings:
        return None, None
    lo, hi = item.params.target_interval
    mean = sum(readings) / len(readings)
    deviation = 0.0 if lo <= mean <= hi else (mean - hi if mean > hi else mean - lo)
    return ("pass" if deviation == 0 else "fail"), round(deviation, 2)


def severity_of(priority: str, status: Status, state: UncertaintyState) -> Severity:
    if state == "not_observable" or status != "fail":
        return "info"
    if priority == "critical":
        return "error"
    if priority == "major":
        return "error" if state == "confident" else "warning"
    return "warning"


def fixability_of(check_id: str, status: Status, previous: list[Status], failed_targeted: int = 0) -> Fixability:
    """Prior per check, then the trajectory. `failed_targeted` counts the revisions that aimed at this item and
    whose take still failed it, the current round included: BACKEND_LIMITED_AFTER of them -> backend_limited.
    An item that flipped between pass and fail across rounds -> retry_fixable."""
    if status == "fail" and failed_targeted >= BACKEND_LIMITED_AFTER:
        return "backend_limited"
    if "pass" in previous and "fail" in previous:
        return "retry_fixable"
    return FIXABILITY_PRIOR[check_id]


def aggregate(item: ChecklistItem, raws: list[RawVerdict], previous: list[Status], failed_targeted: int = 0) -> Verdict:
    mine = [r for r in raws if r.item_id == item.id]
    # The readings of the verifier: two with the item order reversed, and a third before a release.
    verifier = [r for r in mine if "/verifier" in r.source or r.source.endswith("/confirm")]
    tools = [r for r in mine if r.source.startswith("tool/")]
    if not verifier and not tools:
        raise ValueError(f"no evidence for item {item.id}")
    run = verifier[0] if verifier else None
    visibility = run.visibility if run else "seen_clearly"
    readings = [_intensity_status(item, r) for r in verifier]
    readings = [(s or r.status, d) for (s, d), r in zip(readings, verifier)]
    status, deviation = readings[0] if readings else (tools[0].status, None)
    # A failure in more than half of the readings stands. A failure in half of them or fewer is reported with the
    # state uncertain: one of two, or one of three.
    fails = sum(s == "fail" for s, _ in readings)
    readings_agree = fails == 0 or 2 * fails > len(readings)
    if fails:
        status = "fail"
    decided_by_tools = bool(tools) and item.check_id in TOOL_DECIDES
    if decided_by_tools:
        # Dialogue: the ASR tool and a model that was not told the line. One exact hearing is enough to pass.
        statuses = [x.status for x in tools]
        status = "pass" if "pass" in statuses else "fail"
        deviation = min((x.value for x in tools if x.value is not None), default=None)
        tool_agree = len(set(statuses)) == 1 and statuses[0] != "uncertain"
    else:
        tool_agree = (tools[0].status == run.status) if tools and run else None
    if visibility == "not_observable":
        state: UncertaintyState = "not_observable"
    elif tools:
        state = "confident" if tool_agree or (run is None and not decided_by_tools) else "uncertain"
    else:
        state = "confident" if visibility == "seen_clearly" and status != "uncertain" else "uncertain"
    if state == "confident" and not readings_agree and not decided_by_tools:
        state = "uncertain"
    evidence = [f"{r.source}: {r.evidence}" for r in mine if r.evidence]
    severity = severity_of(item.priority, status, state)
    if severity == "error" and item.check_id in WARN_ONLY:
        severity = "warning"
    return Verdict(item_id=item.id, status=status, severity=severity, uncertainty_state=state,
                   fixability=fixability_of(item.check_id, status, previous, failed_targeted),
                   signals=Signals(order_swap_agree=readings_agree if len(verifier) > 1 else None, second_family_agree=None, tool_agree=tool_agree, visibility=visibility),
                   evidence=evidence, deviation=deviation)


def feedback_sheet(checklist: Checklist, raws: list[RawVerdict], previous: dict[str, list[Status]], round_: int, take_sha256: str,
                   cost_usd: float, failed_targets: dict[str, int] | None = None, targets: list[str] | None = None) -> FeedbackSheet:
    """`failed_targets`: per item, earlier revisions that aimed at it and failed. `targets`: the items this round's
    revision aimed at; an item among them that fails now counts once more."""
    counts = dict(failed_targets or {})
    verdicts = []
    for i in checklist.items:
        v = aggregate(i, raws, previous.get(i.id, []), counts.get(i.id, 0))
        if v.status == "fail" and i.id in (targets or []):
            v = aggregate(i, raws, previous.get(i.id, []), counts.get(i.id, 0) + 1)
        verdicts.append(v)
    # Intensity is the strength of the scripted emotion. When the emotion item fails, the intensity item fails with it.
    emotion = next((v for v in verdicts if v.item_id.startswith("C1.") and v.status == "fail"), None)
    if emotion:
        priority = {i.id: i.priority for i in checklist.items}
        for n, v in enumerate(verdicts):
            if v.item_id.startswith("C2.") and v.status != "fail":
                verdicts[n] = v.model_copy(update={
                    "status": "fail", "uncertainty_state": emotion.uncertainty_state, "severity": severity_of(priority[v.item_id], "fail", emotion.uncertainty_state),
                    "evidence": [f"rule: {emotion.item_id} failed, so the strength of the scripted emotion is not met"] + v.evidence})
    return FeedbackSheet(shot_id=checklist.shot_id, round=round_, take_sha256=take_sha256, verdicts=verdicts, cost_usd=cost_usd)
