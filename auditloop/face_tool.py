"""Facial expression measurements for one take (Py-Feat). Run as a process of its own:
    python -m auditloop.face_tool take.mp4
The last line of the output is JSON: per second the two strongest basic expressions on the largest face, with
neutral, valence and arousal, and the same for the whole clip."""
from __future__ import annotations

import json
import os
import sys
import warnings

EXPRESSIONS = ("Happy", "Sad", "Surprise", "Fear", "Disgust", "Anger")


def timeline(video: str) -> dict:
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    warnings.filterwarnings("ignore")
    import pandas as pd
    import torch
    from feat import Detectorv2

    from .tools import ffprobe
    detector = Detectorv2(device="mps" if torch.backends.mps.is_available() else "cpu")
    df = pd.DataFrame(detector.detect(video, data_type="video", skip_frames=4, batch_size=8, progress_bar=False))
    if df.empty or "frame" not in df.columns:
        return {"seconds": [], "whole": None}
    df["_area"] = df["FaceRectWidth"] * df["FaceRectHeight"]
    df = df.sort_values("_area", ascending=False).groupby("frame").first().reset_index().sort_values("frame")
    df["_second"] = (df["frame"] / ffprobe(video).fps).astype(int)
    seconds = []
    for s, g in df.groupby("_second"):
        top = sorted(((e, float(g[e].mean())) for e in EXPRESSIONS), key=lambda x: -x[1])[:2]
        seconds.append({"second": int(s), "top": [[e, round(v, 2)] for e, v in top], "neutral": round(float(g["Neutral"].mean()), 2),
                        "valence": round(float(g["valence"].mean()), 2), "arousal": round(float(g["arousal"].mean()), 2)})
    whole = sorted(((e, round(float(df[e].mean()), 2)) for e in EXPRESSIONS), key=lambda x: -x[1])[:3]
    return {"seconds": seconds, "whole": {"top": [list(x) for x in whole], "neutral": round(float(df["Neutral"].mean()), 2),
                                           "valence": round(float(df["valence"].mean()), 2), "arousal_mean": round(float(df["arousal"].mean()), 2),
                                           "arousal_peak": round(float(df["arousal"].max()), 2)}}


if __name__ == "__main__":
    print(json.dumps(timeline(sys.argv[1])))
