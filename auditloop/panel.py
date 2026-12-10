"""Verifier panel: three specialist verifiers, one per family (A script fidelity, B rendering
integrity, C dramatic performance). Each is one call to the verifier model with the take and that family's
items. Picture and sound arrive in one stream; Gemini samples the frames itself and is told to inspect at 10 frames
per second. The panel sees the take and the checklist only; it never sees the trajectory."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .cache import Cache, sha256_file
from .config import CACHE_DIR, FACE_TOOL, PANEL_RUNS, VERIFIER_TRANSPORT
from .openrouter import ChatJSONError
from .schemas import Checklist, ChecklistItem, Family, Observation, RawVerdict
from .tools import VERIFIER_FPS, dialogue_status, face_measurements, face_timeline, word_error_rate
from .verifier_io import ask_video

STATUSES = ("pass", "fail", "uncertain", "not_applicable")
VISIBILITIES = ("seen_clearly", "partially_seen", "not_observable")

FAMILY_BRIEF: dict[str, str] = {
    "A": "You check whether the clip shows what the script asks. Rely only on what is visible and audible. "
         "An event that never appears is status fail with visibility seen_clearly, not uncertain. A named object "
         "must be that object: a clipboard is not a portfolio, a cup is not a bottle. Do not ask for more than an item "
         "states: an item that says she pushes him with her hands is met by one hand or by two.",
    "B": "You check picture and sound integrity: anatomy, morphing, identity continuity, unintended cuts or freezes, "
         "lip sync, on-screen text. Look at hands and faces closely across the whole clip. Fail an item only for a "
         "defect that a viewer watching once at normal speed would notice: it lasts about a quarter of a second or "
         "longer, or it is large. A smaller glitch that needs frame stepping to see is a pass; describe it in the evidence.",
    "C": "You check the performance: emotion class, intensity, timing, delivery and tone. Rate face and voice "
         "intensity from 0 to 4 (0 flat, 1 mild, 2 clear, 3 strong, 4 extreme) for every item that names an emotion.",
}

VIDEO_NOTES = {
    "gemini": ("The clip is given at {fps} frames per second together with its sound. Brief events such as a blink, a slip "
               "or a flicker are visible at this rate and must not be missed. Give all times in seconds from the start of the clip."),
    "openrouter": ("Before answering, inspect the whole clip at {fps} frames per second or finer, together with its sound. "
                   "Do not judge from one frame per second: brief events such as a blink, a slip or a flicker must not be missed. "
                   "Give all times in seconds from the start of the clip."),
}

OUTPUT_SHAPE = """Watch and listen to the whole clip first. Then answer every item. Return JSON only:
{"items": {"<item id>": {"status": "pass" | "fail" | "uncertain" | "not_applicable",
                         "visibility": "seen_clearly" | "partially_seen" | "not_observable",
                         "evidence": "<one sentence citing MM:SS>",
                         "span": [start_seconds, end_seconds] | null,
                         "face_intensity": 0-4 | null, "voice_intensity": 0-4 | null}}}
"visibility" says how well the clip lets you check the item: seen_clearly when the relevant moment is well visible
or audible, partially_seen when it is partly visible or ambiguous, not_observable when the clip cannot show it.
An absent event is seen_clearly + fail. Use uncertain only when the clip could contain it and you cannot tell."""


class PanelError(RuntimeError):
    pass


def _item_line(i: ChecklistItem) -> str:
    extra = ""
    if i.params.line:
        extra = f' (expected line: "{i.params.line}", language {i.params.language})'
    if i.params.target_interval:
        extra = f" (target intensity {list(i.params.target_interval)} on the 0-4 scale)"
    return f"- {i.id} [{i.kind}]: {i.text}{extra}"


def specialist_prompt(family: Family, items: list[ChecklistItem], transport: str = VERIFIER_TRANSPORT, measurements: str | None = None) -> str:
    """`measurements`: what a tool measured on this take; given to the acting family as evidence."""
    return (f"{VIDEO_NOTES[transport].format(fps=VERIFIER_FPS)}\n\n{FAMILY_BRIEF[family]}\n\nITEMS:\n"
            + "\n".join(_item_line(i) for i in items) + "\n\n" + OUTPUT_SHAPE + (f"\n\n{measurements}" if measurements and family == "C" else ""))


def parse_items(data: dict, items: list[ChecklistItem], source: str) -> list[RawVerdict]:
    """Strict: every item must be answered with a valid status and visibility."""
    block = data.get("items")
    if not isinstance(block, dict):
        raise PanelError(f"{source}: no 'items' object in the answer")
    out = []
    for i in items:
        a = block.get(i.id)
        if not isinstance(a, dict) or a.get("status") not in STATUSES or a.get("visibility") not in VISIBILITIES:
            raise PanelError(f"{source}: item {i.id} missing or malformed: {a!r}")
        span = a.get("span")
        out.append(RawVerdict(item_id=i.id, source=source, status=a["status"], visibility=a["visibility"],
                              evidence=str(a.get("evidence", "")), span=tuple(span) if span else None,
                              face_intensity=a.get("face_intensity"), voice_intensity=a.get("voice_intensity")))
    return out


READINGS = ("verifier", "verifier2")  # the second reading gets the items in reverse order


def _ask(family: Family, items: list[ChecklistItem], reading: str, video: Path, sha: str, cache: Cache,
         transport: str = VERIFIER_TRANSPORT, measurements: str | None = None) -> tuple[list[RawVerdict], list[Observation]]:
    """One specialist call; one retry with the error quoted; then the error is raised."""
    source = f"{family}/{reading}"
    prompt = specialist_prompt(family, list(reversed(items)) if reading == "verifier2" else items, transport, measurements)
    observations: list[Observation] = []
    try:
        data, obs = ask_video(prompt, video, sha, source, cache, transport)
        observations.append(obs)
        return parse_items(data, items, source), observations
    except (PanelError, ChatJSONError) as first:  # a wrong shape, an empty answer or a cut-off answer
        retry = prompt + f"\n\nYour previous answer was rejected: {str(first)[:300]}. Answer every item in the exact shape."
        data, obs = ask_video(retry, video, sha, source + "/retry", cache, transport)
        return parse_items(data, items, source), observations + [obs]


def _read(video: Path, checklist: Checklist, cache: Cache | None, readings: tuple[str, ...], transport: str) -> tuple[list[RawVerdict], list[Observation]]:
    cache = cache or Cache(CACHE_DIR)
    sha = sha256_file(video)
    jobs = [(f, r) for f in ("A", "B", "C") if checklist.family(f) for r in readings]
    raws: list[RawVerdict] = []
    observations: list[Observation] = []
    face = None
    if FACE_TOOL and checklist.family("C"):
        face = face_measurements(face_timeline(video))
        observations.append(Observation(source="tool/face", model_id="py-feat 2.1.5", request_id=None, cost_usd=0.0, text=face, raw_path=None))
    with ThreadPoolExecutor(max_workers=6) as pool:
        for v, o in pool.map(lambda j: _ask(j[0], checklist.family(j[0]), j[1], video, sha, cache, transport, face), jobs):
            raws += v
            observations += o
    return raws, observations


def verify(video: Path, checklist: Checklist, cache: Cache | None = None, runs: int = PANEL_RUNS) -> tuple[list[RawVerdict], list[Observation]]:
    """`runs` readings per family, in parallel."""
    return _read(video, checklist, cache, READINGS[:runs], VERIFIER_TRANSPORT)


def confirm(video: Path, checklist: Checklist, cache: Cache | None = None) -> tuple[list[RawVerdict], list[Observation]]:
    """The reading before a release: every family once more on Google's API, at 10 frames per second with sound."""
    return _read(video, checklist, cache, ("confirm",), "gemini")


HEAR = ('Transcribe every word spoken in this clip exactly as it is spoken, in the language it is spoken in. Do not translate '
        'and do not correct. Write laughter as "ha ha". Return JSON only: {"language": "<two-letter code>", "text": "<the words>"}. '
        'If nobody speaks, return an empty text.')


def hear(video: Path, checklist: Checklist, cache: Cache | None = None) -> tuple[list[RawVerdict], list[Observation]]:
    """A second hearing of the line by a model that is not told what the line should be. Together with the ASR
    tool it decides the dialogue item; the specialist that knows the expected line does not."""
    item = next((i for i in checklist.items if i.check_id == "A1"), None)
    if item is None:
        return [], []
    data, obs = ask_video(HEAR, video, sha256_file(video), "tool/hearing", cache or Cache(CACHE_DIR))
    text, language = str(data.get("text", "")), str(data.get("language", "")).lower()[:2]
    wer = word_error_rate(item.params.line, text, item.params.names)
    verdict = RawVerdict(item_id=item.id, source="tool/hearing", status=dialogue_status(language, wer, item.params.language),
                         visibility="seen_clearly", evidence=f"language={language}, WER={wer:.2f}, heard: {text!r}", value=round(wer, 3))
    return [verdict], [obs]



LOCATE_TEXT = ('Find every burned-in subtitle, caption or watermark in this clip: text laid over the picture, not text that belongs '
               'to the scene such as a sign or a page. Return JSON only: {"texts": [{"start": <seconds>, "end": <seconds>, '
               '"box_2d": [ymin, xmin, ymax, xmax]}]} with box_2d normalised to 0-1000 and enclosing the whole line of text in '
               'every frame of that span. Return {"texts": []} when there is none.')


def locate_text(video: Path, cache: Cache | None = None) -> tuple[list[dict], Observation]:
    """Where and when overlay text is on screen, for the repair tool tools.remove_text."""
    data, obs = ask_video(LOCATE_TEXT, video, sha256_file(video), "tool/locate_text", cache or Cache(CACHE_DIR))
    texts = data.get("texts")
    ok = isinstance(texts, list) and all(isinstance(t, dict) and isinstance(t.get("start"), (int, float)) and isinstance(t.get("end"), (int, float))
                                         and isinstance(t.get("box_2d"), list) and len(t["box_2d"]) == 4 for t in texts)
    if not ok:
        raise PanelError(f"locate_text answered in the wrong shape: {str(data)[:200]}")
    return texts, obs
