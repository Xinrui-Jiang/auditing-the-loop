"""Evidence tools: ffprobe, cut and freeze detection, ASR. Deterministic; no prompts.
Each tool answers the checklist items it covers (B6, B4, A1) with a RawVerdict and an Observation."""
from __future__ import annotations

import json
import os
import re
import string
import subprocess
import sys
import threading
from pathlib import Path

import jiwer
from pydantic import BaseModel

from .schemas import Checklist, Observation, RawVerdict, Status

ASR_MODEL = "mlx-community/whisper-large-v3-turbo"  # whisper-small invented text on quiet or accented takes
WER_FAIL = 0.5  # half the words wrong: fail. Exact match: pass. In between the verifier's hearing decides.
SPOKEN_FORMS = {"gonna": "going to", "wanna": "want to", "gotta": "got to", "kinda": "kind of", "sorta": "sort of", "lemme": "let me",
                "gimme": "give me", "outta": "out of", "dunno": "do not know", "cuz": "because", "cause": "because", "em": "them", "ya": "you",
                "im": "i am", "ive": "i have", "ill": "i will", "id": "i would", "youre": "you are", "youve": "you have", "youll": "you will",
                "hes": "he is", "shes": "she is", "its": "it is", "were": "we are", "weve": "we have", "theyre": "they are", "thats": "that is",
                "whats": "what is", "theres": "there is", "dont": "do not", "doesnt": "does not", "didnt": "did not", "cant": "can not",
                "cannot": "can not", "wont": "will not", "isnt": "is not", "arent": "are not", "wasnt": "was not", "couldnt": "could not",
                "wouldnt": "would not", "shouldnt": "should not", "lets": "let us"}
NAME_LETTERS = 2  # letters by which a heard name may differ from the name in the line
VERIFIER_FPS = 10  # frames per real second the verifiers see
SCENE_THRESHOLD = 0.4
FREEZE_NOISE, FREEZE_MIN_S, FREEZE_FAIL_S = 0.003, 0.5, 1.0
_PUNCT = str.maketrans("", "", string.punctuation + "“”‘’—–…")


class MediaInfo(BaseModel):
    duration_s: float
    width: int
    height: int
    fps: float
    has_audio: bool


class Word(BaseModel):
    word: str
    start: float
    end: float


class Transcript(BaseModel):
    text: str
    language: str
    words: list[Word]


def _ffmpeg_log(args: list[str]) -> str:
    proc = subprocess.run(["ffmpeg", "-nostats", "-hide_banner", *args, "-f", "null", "-"], capture_output=True, text=True)
    return proc.stderr


def ffprobe(video: Path) -> MediaInfo:
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video)],
                         capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    video_stream = next(s for s in data["streams"] if s["codec_type"] == "video")
    num, _, den = video_stream["avg_frame_rate"].partition("/")
    return MediaInfo(duration_s=float(data["format"]["duration"]), width=video_stream["width"], height=video_stream["height"],
                     fps=round(float(num) / float(den), 3), has_audio=any(s["codec_type"] == "audio" for s in data["streams"]))


def scene_cuts(video: Path) -> list[float]:
    log = _ffmpeg_log(["-i", str(video), "-vf", f"select='gt(scene,{SCENE_THRESHOLD})',showinfo", "-an"])
    return [round(float(t), 2) for t in re.findall(r"Parsed_showinfo.*?pts_time:\s*([0-9.]+)", log)]


def freezes(video: Path) -> list[tuple[float, float]]:
    log = _ffmpeg_log(["-i", str(video), "-vf", f"freezedetect=n={FREEZE_NOISE}:d={FREEZE_MIN_S}", "-an"])
    starts = [float(x) for x in re.findall(r"freeze_start:\s*([0-9.]+)", log)]
    ends = [float(x) for x in re.findall(r"freeze_end:\s*([0-9.]+)", log)]
    return [(round(s, 2), round(e, 2)) for s, e in zip(starts, ends)]


_ASR_LOCK = threading.Lock()  # mlx-whisper is not thread-safe: concurrent calls returned "Thank you." for every take


def transcribe(video: Path, model: str = ASR_MODEL) -> Transcript:
    """No initial prompt is given to whisper, so the transcript is independent of the scripted line."""
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    import mlx_whisper  # heavy import, kept local

    with _ASR_LOCK:
        result = mlx_whisper.transcribe(str(video), path_or_hf_repo=model, word_timestamps=True, temperature=0.0,
                                        condition_on_previous_text=False, verbose=None)
    words = [Word(word=w["word"].strip(), start=round(float(w["start"]), 2), end=round(float(w["end"]), 2))
             for seg in result["segments"] for w in seg["words"]]
    return Transcript(text=result["text"].strip(), language=result["language"], words=words)


def normalise_speech(text: str) -> str:
    """Lower-case, dashes and ellipses become spaces (so "mistress—she's" stays two words), other punctuation goes."""
    spaced = re.sub(r"[-–—…]", " ", text.lower())
    words = re.sub(r"\s+", " ", spaced.translate(_PUNCT)).strip()
    words = " ".join(SPOKEN_FORMS.get(x, x) for x in words.split())  # "gonna" and "going to" are the same speech
    return re.sub(r"\b(?:(?:ha)+h?\s*)+\b", "haha ", words).strip()  # laughter is one token however it is spelled


def _edit_distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def _heard_names(hypothesis: str, names: list[str]) -> str:
    """A transcriber spells a name it does not know as a word it knows: "Nancy" for "Nan Xi". One heard word, or
    two in a row, that differ from a name by at most NAME_LETTERS letters are replaced by the name. Names of fewer
    than five letters get no such tolerance. Every other word still has to match exactly."""
    words = hypothesis.split()
    for name in names:
        target = normalise_speech(name).split()
        joined = "".join(target)
        if len(joined) < 5:
            continue
        out, i = [], 0
        while i < len(words):
            n = next((n for n in (2, 1) if i + n <= len(words) and _edit_distance("".join(words[i:i + n]), joined) <= NAME_LETTERS), 0)
            out += target if n else [words[i]]
            i += n or 1
        words = out
    return " ".join(words)


def word_error_rate(reference: str, hypothesis: str, names: list[str] | None = None) -> float:
    ref, hyp = normalise_speech(reference), _heard_names(normalise_speech(hypothesis), names or [])
    if not hyp:
        return 1.0
    if ref.replace(" ", "") == hyp.replace(" ", ""):  # "Nanxi" for "Nan Xi": the same sounds, split differently
        return 0.0
    return float(jiwer.wer(ref, hyp))


def dialogue_status(language: str, wer: float, expected_language: str) -> Status:
    if language != expected_language or wer >= WER_FAIL:
        return "fail"
    if wer == 0:
        return "pass"
    return "uncertain"


def tool_verdicts(video: Path, checklist: Checklist, expected_duration_s: int, expected_short_side: int) -> tuple[list[RawVerdict], list[Observation]]:
    """Answer the B6, B4 and A1 items of the checklist from tools. Items the checklist lacks are skipped."""
    verdicts: list[RawVerdict] = []
    observations: list[Observation] = []
    info = ffprobe(video)
    by_check = {i.check_id: i for i in checklist.items}
    if "B6" in by_check:
        short_side = min(info.width, info.height)  # providers round 480p to 480-496 px
        ok = (abs(info.duration_s - expected_duration_s) <= 0.6 and abs(short_side - expected_short_side) <= 0.1 * expected_short_side
              and info.height > info.width and info.has_audio)
        text = f"{info.width}x{info.height}, {info.duration_s:.2f} s, {info.fps} fps, audio={'yes' if info.has_audio else 'no'}"
        verdicts.append(RawVerdict(item_id=by_check["B6"].id, source="tool/ffprobe", status="pass" if ok else "fail",
                                   visibility="seen_clearly", evidence=text))
        observations.append(Observation(source="tool/ffprobe", model_id="ffprobe", request_id=None, cost_usd=0.0, text=text, raw_path=None))
    if "B4" in by_check:
        cuts, frozen = scene_cuts(video), freezes(video)
        frozen_s = sum(e - s for s, e in frozen)
        text = f"scene cuts at {cuts}; frozen spans {frozen} ({frozen_s:.1f} s)"
        status: Status = "fail" if cuts or frozen_s >= FREEZE_FAIL_S else "pass"
        span = (cuts[0], cuts[0]) if cuts else (frozen[0] if frozen else None)
        verdicts.append(RawVerdict(item_id=by_check["B4"].id, source="tool/ffmpeg", status=status, visibility="seen_clearly", evidence=text, span=span))
        observations.append(Observation(source="tool/ffmpeg", model_id="ffmpeg scene+freezedetect", request_id=None, cost_usd=0.0, text=text, raw_path=None))
    if "A1" in by_check and info.has_audio:
        item = by_check["A1"]
        transcript = transcribe(video)
        wer = word_error_rate(item.params.line, transcript.text, item.params.names)
        status = dialogue_status(transcript.language, wer, item.params.language)
        text = f"language={transcript.language}, WER={wer:.2f}, heard: {transcript.text!r}"
        span = (transcript.words[0].start, transcript.words[-1].end) if transcript.words else None
        verdicts.append(RawVerdict(item_id=item.id, source="tool/asr", status=status, visibility="seen_clearly", evidence=text, span=span, value=round(wer, 3)))
        observations.append(Observation(source="tool/asr", model_id=ASR_MODEL, request_id=None, cost_usd=0.0, text=transcript.model_dump_json(), raw_path=None))
    elif "A1" in by_check:
        verdicts.append(RawVerdict(item_id=by_check["A1"].id, source="tool/asr", status="fail", visibility="seen_clearly", evidence="no audio stream"))
    return verdicts, observations


def frame_sheet(video: Path, out: Path, start: float, end: float, frames: int, columns: int, width: int | None) -> list[float]:
    """Tile `frames` frames taken evenly between start and end into one jpg, in reading order. Returns their times.
    The Analyser agent cannot watch video; these sheets are what it sees."""
    span = max(end - start, 0.1)
    scale = f",scale={width}:-2" if width else ""
    rows = -(-frames // columns)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{span:.2f}", "-i", str(video),
                    "-vf", f"fps={frames}/{span:.3f}{scale},tile={columns}x{rows}:padding=4", "-frames:v", "1", str(out)], check=True)
    return [round(start + span * (i + 0.5) / frames, 1) for i in range(frames)]



def remove_text(video: Path, out: Path, texts: list[dict]) -> int:
    """Repair tool: paint over burned-in subtitles. `texts` says roughly where and when they are on screen:
    [{"start": s, "end": s, "box_2d": [ymin, xmin, ymax, xmax]}] with the box on a 0-1000 scale. The model's boxes
    can be off by a few percent, so the letters are found inside a wider band: bright, unsaturated pixels that stay
    in place for most of the span, in blobs of letter size. A subtitle does not move; a hand or a collar under it
    does, or is larger than a letter. Those pixels are repainted from their surroundings in every frame of the
    span. The sound is copied. Returns the number of frames changed."""
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(video))
    fps, w, h = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    masks = [np.zeros((h, w), np.uint8) for _ in frames]
    for t in texts:
        y0, x0, y1, x1 = (v / 1000 for v in t["box_2d"])
        ya, yb = max(0, int((y0 - 0.06) * h)), min(h, int((y1 + 0.06) * h))
        xa, xb = max(0, int((x0 - 0.12) * w)), min(w, int((x1 + 0.12) * w))
        inside = [i for i in range(len(frames)) if t["start"] <= i / fps <= t["end"]]
        if not inside:
            continue
        strokes = []
        for i in inside:
            hsv = cv2.cvtColor(frames[i][ya:yb, xa:xb], cv2.COLOR_BGR2HSV)
            strokes.append((hsv[..., 2] > 185) & (hsv[..., 1] < 70))  # bright and unsaturated
        steady = (np.mean(strokes, axis=0) >= 0.6).astype(np.uint8)  # in place for most of the span
        count, labels, stats, _ = cv2.connectedComponentsWithStats(steady, connectivity=8)
        line_h = (y1 - y0) * h
        letters = np.zeros_like(steady)
        for c in range(1, count):
            if stats[c, cv2.CC_STAT_HEIGHT] <= 1.3 * line_h and stats[c, cv2.CC_STAT_WIDTH] <= 2.5 * line_h:
                letters[labels == c] = 255
        letters = cv2.dilate(letters, np.ones((7, 7), np.uint8))  # widen over the dark outline
        for i in range(len(frames)):
            if t["start"] - 0.25 <= i / fps <= t["end"] + 0.25:
                masks[i][ya:yb, xa:xb] |= letters
    silent = out.with_suffix(".silent.mp4")
    writer = cv2.VideoWriter(str(silent), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    changed = 0
    for frame, mask in zip(frames, masks):
        if mask.any():
            frame = cv2.inpaint(frame, mask, 5, cv2.INPAINT_TELEA)
            changed += 1
        writer.write(frame)
    writer.release()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(video), "-map", "0:v", "-map", "1:a?",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", str(out)], check=True)
    silent.unlink()
    return changed


_FACE_LOCK = threading.Lock()


def face_timeline(video: Path) -> dict:
    """Measurement tool for the acting checks (Py-Feat, auditloop/face_tool.py). Per second: the two strongest basic
    expressions on the largest face, with neutral, valence and arousal. It measures the face; it does not judge
    the acting. The model runs in its own process: loaded next to the speech recogniser it crashes the interpreter."""
    with _FACE_LOCK:
        proc = subprocess.run([sys.executable, "-m", "auditloop.face_tool", str(video)], capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"face tool failed (exit {proc.returncode}): {proc.stderr[-400:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def face_measurements(timeline: dict) -> str:
    """The measurements as text, for the acting verifier and for the agent."""
    lines = ["MEASUREMENTS FROM A FACE-ANALYSIS TOOL (the largest face in the frame, six frames per second).",
             "The tool knows seven basic expressions only: happy, sad, surprise, fear, disgust, anger, neutral. It cannot name mixed or social "
             "emotions such as scorn or suspicion, and it can be wrong on generated faces. Valence runs from -1 (negative) to +1 (positive); "
             "arousal from -1 (calm) to +1 (excited).",
             "Use the measurements as evidence about what the face shows. They do not decide. When they disagree with what you see, say so in the evidence."]
    if not timeline["seconds"]:
        return "\n".join(lines + ["The tool found no face in this take."])
    for s in timeline["seconds"]:
        (e1, v1), (e2, v2) = s["top"]
        lines.append(f"second {s['second']}: {e1} {v1:.2f}, {e2} {v2:.2f}; neutral {s['neutral']:.2f}; valence {s['valence']:+.2f}; arousal {s['arousal']:+.2f}")
    w = timeline["whole"]
    lines.append("whole clip: " + ", ".join(f"{e} {v:.2f}" for e, v in w["top"]) + f"; neutral {w['neutral']:.2f}; valence {w['valence']:+.2f}; "
                 f"arousal mean {w['arousal_mean']:+.2f}, peak {w['arousal_peak']:+.2f}")
    return "\n".join(lines)
