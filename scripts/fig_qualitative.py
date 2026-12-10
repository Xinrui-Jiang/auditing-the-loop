"""Qualitative figure for the report: frames of selected takes of one shot, side by side.
Under the first take is the script; under each later take is the guidance that was added before it, in green.
Reads a finished run only.
Usage: python scripts/fig_qualitative.py DB-63 [--run final] [--out docs/figures/fig_db63_qualitative.png]"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from auditloop.config import ROOT, RUNS, prompt_rows
from auditloop.schemas import Trajectory

INK, GREY, GREEN = "#1F1F1F", "#7A7A7A", "#1E7B3C"
SANS = "/System/Library/Fonts/Helvetica.ttc"
# per shot: the takes to show (index in the trajectory) and the times of their frames
PLAN = {
    "DB-63": [(0, [1.5, 5.5]), (1, [2.5, 5.5]), (2, [1.5, 5.5])],
    "DB-33": [(0, [3.0, 6.0]), (1, [3.0, 6.0])],
}
WIDTH, GAP, SIZE, LEAD, TOP = 2416, 44, 31, 41, 62


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(SANS, size)


def frame(video: Path, t: float, width: int) -> Image.Image:
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1", "-vf", f"scale={width}:-2", f.name], check=True)
        return Image.open(f.name).convert("RGB")


def wrap(draw: ImageDraw.ImageDraw, text: str, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        if line and draw.textlength(line + " " + word, font=font(SIZE)) > width:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    return lines + [line] if line else lines


def panel(title: str, video: Path, times: list[float], label: str, text: str, colour: str, width: int) -> Image.Image:
    fw = (width - 12 * (len(times) - 1)) // len(times)
    frames = [frame(video, t, fw) for t in times]
    fh = frames[0].height
    lines = wrap(ImageDraw.Draw(Image.new("RGB", (10, 10))), text, width)
    im = Image.new("RGB", (width, TOP + fh + 44 + LEAD + len(lines) * LEAD + 8), "white")
    d = ImageDraw.Draw(im)
    d.text((0, 6), title, font=font(42), fill=INK)
    for i, fr in enumerate(frames):
        x = i * (fw + 12)
        im.paste(fr, (x, TOP))
        d.text((x + fw / 2, TOP + fh + 6), f"{times[i]:.1f} s", font=font(28), fill=GREY, anchor="ma")
    y = TOP + fh + 44
    d.text((0, y), label, font=font(SIZE - 3), fill=GREY)
    for k, ln in enumerate(lines):
        d.text((0, y + LEAD * (k + 1)), ln, font=font(SIZE), fill=colour)
    return im


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("shot")
    ap.add_argument("--run", default="final")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    row = prompt_rows()[a.shot]
    tr = Trajectory.model_validate_json((RUNS / a.run / a.shot / "trajectory.json").read_text())
    script = row["prompt"].split("\n")[1]
    plan = PLAN[a.shot]
    width = (WIDTH - GAP * (len(plan) - 1)) // len(plan)
    panels, seen = [], []
    for k, times in plan:
        r = tr.rounds[k]
        released = tr.status == "output" and k == tr.output_round
        title = f"Take {k + 1}" + (", released" if released else "")
        if not panels:
            panels.append(panel(title, Path(r.take_path), times, "script in the prompt", script, INK, width))
        else:
            new = [g for g in r.guidance if g not in seen]
            panels.append(panel(title, Path(r.take_path), times, "added to the prompt", " ".join(new), GREEN, width))
        seen = list(r.guidance)
    im = Image.new("RGB", (WIDTH, max(p.height for p in panels)), "white")
    for i, p in enumerate(panels):
        im.paste(p, (i * (width + GAP), 0))
        if i:
            ImageDraw.Draw(im).line([(i * (width + GAP) - GAP // 2, 10), (i * (width + GAP) - GAP // 2, im.height - 10)], fill="#DDDDDD", width=2)
    out = a.out or ROOT / "docs/figures" / f"fig_{a.shot.lower().replace('-', '')}_qualitative.png"
    im.save(out)
    print(out, im.size)


if __name__ == "__main__":
    main()
