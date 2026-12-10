"""The Analyser: a Claude Code agent with two skills.

One headless `claude -p` session per shot, resumed on every call. The agent works in <shot dir>/agent/ on files
this module prepares, writes its answer under out/, and runs a validator script from the skill folder. This
module runs the same validator again and treats its own run as the authority. A second failed validation stops
the shot with AgentError; nothing is replaced by another method."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .config import ANALYSER_MODEL, ASPECT_RATIO, DATA, DURATION_S, RESOLUTION, ROOT, SKILLS
from .schemas import CHECK_DEFAULTS, SPAN_FIELDS, Checklist, ChecklistItem, Decision, FeedbackSheet, ItemParams, RawVerdict, Trajectory
from .tools import Transcript, ffprobe, frame_sheet

CALL_TIMEOUT_S = 900
# --strict-mcp-config and --setting-sources keep personal plugins and MCP servers out of the agent's context.
CLAUDE_FLAGS = ["--output-format", "json", "--model", ANALYSER_MODEL, "--strict-mcp-config", "--setting-sources", "project",
                "--permission-mode", "dontAsk", "--max-turns", "30", "--tools", "Read,Write,Edit,Bash,Skill",
                "--allowedTools", "Read(./**)", f"Read(/{SKILLS}/**)", "Write(./out/**)", "Edit(./out/**)", "Bash(python3 *check_*.py *)",
                "--disallowedTools", "WebFetch", "WebSearch", "Agent"]


class AgentError(RuntimeError):
    """The agent call failed, or its output did not pass validation twice. The shot stops here."""


def clean_env() -> dict[str, str]:
    """A minimal environment for the agent process; it uses the local Claude Code login."""
    keep = {k: os.environ[k] for k in ("HOME", "PATH", "USER") if k in os.environ}
    return keep | {"LANG": "en_US.UTF-8", "TMPDIR": os.environ.get("TMPDIR", "/tmp"), "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def _call(agent_dir: Path, message: str) -> dict:
    """One turn of the shot's session. The session id is kept in session.json; every call is logged in calls.jsonl."""
    session_file = agent_dir / "session.json"
    cmd = ["claude", "-p", message]
    if session_file.exists():
        cmd += ["--resume", json.loads(session_file.read_text())["session_id"]]
    proc = subprocess.run(cmd + CLAUDE_FLAGS, cwd=agent_dir, env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=CALL_TIMEOUT_S)
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise AgentError(f"claude -p gave no JSON (exit {proc.returncode}): {proc.stdout[:300]} {proc.stderr[:300]}") from e
    if proc.returncode != 0 or result.get("is_error"):
        raise AgentError(f"claude -p failed (exit {proc.returncode}): {str(result.get('result'))[:500]}")
    session_file.write_text(json.dumps({"session_id": result["session_id"]}))
    usage = {m: {k: v for k, v in u.items() if k.endswith("Tokens")} for m, u in result["modelUsage"].items()}
    with (agent_dir / "calls.jsonl").open("a") as f:
        f.write(json.dumps({"message": message[:200], "turns": result["num_turns"], "duration_ms": result["duration_ms"],
                            "usage": usage, "reply": str(result["result"])[:300]}) + "\n")
    return result


def _validate(agent_dir: Path, script: str, target: str) -> tuple[bool, str]:
    """Run a skill's validator on a file the agent wrote. A missing file counts as a failed validation."""
    if not (agent_dir / target).exists():
        return False, f"ERROR {target} does not exist\nFAILED"
    proc = subprocess.run(["python3", str(SKILLS / script), target], cwd=agent_dir, capture_output=True, text=True)
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def _ask_until_valid(agent_dir: Path, message: str, script: str, target: str) -> str:
    """Send the message; if the file does not validate, send the validator's report once; then give up."""
    _call(agent_dir, message)
    ok, report = _validate(agent_dir, script, target)
    if not ok:
        _call(agent_dir, f"{target} failed validation:\n{report}\nFix the file and run the validator again.")
        ok, report = _validate(agent_dir, script, target)
    if not ok:
        raise AgentError(f"{agent_dir.parent.name}: {target} failed validation twice:\n{report}")
    return report


def prepare(row: dict, shot_dir: Path) -> Path:
    """Create <shot dir>/agent with shot.json. The dataset's emotion, intensity and sound labels are left out:
    the agent decides them from the script."""
    agent_dir = shot_dir / "agent"
    (agent_dir / "out").mkdir(parents=True, exist_ok=True)
    link = agent_dir / ".claude"
    if not link.exists():
        link.symlink_to(ROOT / ".claude")  # the project skills, visible from the agent's working directory
    shot = {"shot_id": row["shot_id"], "script": row["prompt_raw"], "base_prompt": row["prompt"], "line": row["line"],
            "speaker": row["speaker_role"], "language": "en", "script_spans": [row[f] for f in SPAN_FIELDS if row[f]],
            "spec": {"duration_s": DURATION_S, "aspect_ratio": ASPECT_RATIO, "resolution": RESOLUTION, "audio": True}}
    (agent_dir / "shot.json").write_text(json.dumps(shot, indent=1, ensure_ascii=False))
    return agent_dir


def _to_checklist(row: dict, data: dict) -> Checklist:
    items = []
    for i in data["items"]:
        params = dict(i["params"])
        if i["check_id"] in ("A2", "A3"):
            params["element"] = i["basis"][0]
        items.append(ChecklistItem(id=i["id"], check_id=i["check_id"], kind=i["kind"], text=i["text"], priority=i["priority"],
                                   evidence=CHECK_DEFAULTS[i["check_id"]][1], params=ItemParams(**params),
                                   basis=i["basis"], advisory=i["advisory"]))
    return Checklist(shot_id=row["shot_id"], prompt=row["prompt"], script_spans=[row[f] for f in SPAN_FIELDS if row[f]],
                     items=items, conflicts=data["conflicts"], author=f"claude-code/{ANALYSER_MODEL}")


def write_checklist(row: dict, shot_dir: Path) -> Checklist:
    """Round 0 of the Analyser agent. Writes <shot dir>/checklist.json and the frozen copy the agent reads later."""
    agent_dir = prepare(row, shot_dir)
    _ask_until_valid(agent_dir, f"/write-checklist {row['shot_id']}", "write-checklist/scripts/check_checklist.py", "out/checklist.json")
    checklist = _to_checklist(row, json.loads((agent_dir / "out/checklist.json").read_text()))
    (shot_dir / "checklist.json").write_text(checklist.model_dump_json(indent=2))
    (agent_dir / "checklist.json").write_text(checklist.model_dump_json(indent=2))
    return checklist


LESSONS = DATA / "lessons.md"  # cross-shot lessons the agent reads; fixed during an experiment


def compose_prompt(base_prompt: str, guidance: list[str], framing: str | None = None) -> str:
    """The prompt of a round: the dataset prompt, then the agent's guidance sentences. The script is never changed.
    `framing`, when set, replaces the camera words of the header line: "Vertical 9:16 framing. <framing>"."""
    base = base_prompt.rstrip()
    if framing:
        header, rest = base.split("\n", 1)
        base = f"{header.split(',')[0]}. {framing}\n{rest}"
    return base + ("\n" + " ".join(guidance) if guidance else "")


def prepare_round(agent_dir: Path, k: int, video: Path, sheet: FeedbackSheet, raws: list[RawVerdict], guidance: list[str],
                  transcript: Transcript | None, framing: str | None = None, face: str | None = None) -> None:
    """Put what the agent needs to know about round k into rounds/<k>/: the sheet, the transcript, frame sheets
    and feedback.md, a table of every item with the blocking ones first."""
    rdir = agent_dir / "rounds" / str(k)
    (rdir / "frames").mkdir(parents=True, exist_ok=True)
    (rdir / "sheet.json").write_text(sheet.model_dump_json(indent=1))
    (rdir / "guidance.json").write_text(json.dumps(guidance, indent=1))
    (rdir / "framing.json").write_text(json.dumps(framing))
    (rdir / "face.txt").write_text(face or "No face measurements for this take.")
    (rdir / "asr.json").write_text(transcript.model_dump_json(indent=1) if transcript else json.dumps({"text": "", "language": None, "words": []}))
    duration = ffprobe(video).duration_s
    times = {"overview.jpg": frame_sheet(video, rdir / "overview.jpg", 0.0, duration, 12, 6, 248)}
    spans = {r.item_id: r.span for r in raws if r.span}
    blocking = {v.item_id for v in sheet.blocking()}
    order = sorted(sheet.verdicts, key=lambda v: (v.item_id not in blocking, v.status == "pass"))
    lines = [f"# Round {k}: feedback", "", "| item | status | severity | uncertainty | fixability | span (s) | evidence |", "|---|---|---|---|---|---|---|"]
    for v in order:
        span = spans.get(v.item_id)
        if span and v.status != "pass":
            start, end = max(0.0, span[0] - 0.5), min(duration, span[1] + 0.5)
            times[f"frames/{v.item_id}.jpg"] = frame_sheet(video, rdir / "frames" / f"{v.item_id}.jpg", start, end, 6, 3, None)
        evidence = " / ".join(v.evidence[:2]).replace("|", ";").replace("\n", " ")[:400]
        lines.append(f"| {v.item_id}{' BLOCKING' if v.item_id in blocking else ''} | {v.status} | {v.severity} | {v.uncertainty_state} | "
                     f"{v.fixability} | {f'{span[0]:.1f}-{span[1]:.1f}' if span else ''} | {evidence} |")
    lines += ["", "Times of the frames in each sheet, in reading order (seconds):"] + [f"- {name}: {', '.join(str(x) for x in ts)}" for name, ts in times.items()]
    (rdir / "feedback.md").write_text("\n".join(lines) + "\n")


def write_history(agent_dir: Path, trajectory: Trajectory, sheets: list[FeedbackSheet], takes_left: int) -> None:
    """history.md: every round's parent, action, guidance and reasoning, and what changed against its parent."""
    status = [{v.item_id: v.status for v in s.verdicts} for s in sheets]
    lines = [f"Takes left: {takes_left}", ""]
    for r, sheet in zip(trajectory.rounds, sheets):
        head = "original prompt" if r.branched_from is None else f"{r.action} from round {r.branched_from}"
        lines += [f"## Round {r.round}: {head}", "guidance: " + (" ".join(r.guidance) if r.guidance else "(none)")]
        if r.framing:
            lines.append(f"framing: {r.framing}")
        if r.rationale:
            lines += [f"your rationale: {r.rationale}", f"targets: {', '.join(r.targets) or '(none)'}"]
        if r.branched_from is not None:
            before, now = status[r.branched_from], status[r.round]
            pick = lambda a, b: ", ".join(i for i in now if before.get(i) == a and now[i] == b) or "(none)"
            lines += [f"repaired: {pick('fail', 'pass')}", f"still failing: {pick('fail', 'fail')}", f"went from pass to fail: {pick('pass', 'fail')}"]
        lines += [f"blocking after this round: {', '.join(v.item_id for v in sheet.blocking()) or '(none)'}", ""]
    (agent_dir / "history.md").write_text("\n".join(lines))


def decide(agent_dir: Path, shot_id: str, k: int, takes_left: int, trajectory: Trajectory, sheets: list[FeedbackSheet], run_dir: Path) -> Decision:
    """Ask the agent what to do after round k. Rounds 0..k must already be prepared with prepare_round()."""
    write_history(agent_dir, trajectory, sheets, takes_left)
    (agent_dir / "lessons.md").write_text(LESSONS.read_text())
    target = f"out/decision_r{k}.json"
    _ask_until_valid(agent_dir, f"/revise-prompt {shot_id} {k} {takes_left}", "revise-prompt/scripts/check_decision.py", target)
    decision = Decision.model_validate_json((agent_dir / target).read_text())
    if decision.lessons:  # collected for a later revision of lessons.md; never fed back during the run
        with (run_dir / "lessons_new.md").open("a") as f:
            f.writelines(f"- [{shot_id} after round {k}] {x.get('check', '')}: {x.get('text', '')}\n" for x in decision.lessons)
    return decision

