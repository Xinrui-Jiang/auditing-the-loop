"""The judge baseline: the loop stops at the first accepted take, and a resumed run reuses the stored prompt."""
import json

from auditloop import judge_baseline as baseline
from auditloop.schemas import Take


def _take(shot_id, k, round_dir):
    return Take(shot_id=shot_id, round=k, path=str(round_dir / "take.mp4"), backend="seedance-2.0-mini", seed=None, duration_s=8,
                resolution="480p", aspect_ratio="9:16", prompt_sha256="p" * 64, sha256=f"{k}" * 64, cost_usd=0.28, request_id="x", latency_s=1.0)


def test_judge_loop_stops_at_first_accepted_take(tmp_path, monkeypatch):
    answers = iter([(False, ["the line is missing"], 0.03), (True, [], 0.03)])
    prompts = []
    monkeypatch.setattr(baseline, "first_take", lambda row, d, pool, backend, log: _take(row["shot_id"], 0, d))
    monkeypatch.setattr(baseline, "generate_with_one_retry", lambda prompt, sid, k, d, backend, log: prompts.append(prompt) or _take(sid, k, d))
    monkeypatch.setattr(baseline, "judge", lambda video, sha, original, cache: next(answers))
    monkeypatch.setattr(baseline, "rewrite", lambda original, current, problems, cwd: current + " She says the line.")
    row = {"shot_id": "DB-1", "prompt": "A woman looks up."}
    result = baseline.run_shot_judge(row, tmp_path, takes=3, log=lambda m: None)
    assert result["status"] == "accepted" and result["output_round"] == 1 and len(result["rounds"]) == 2
    assert prompts == ["A woman looks up. She says the line."]
    assert (tmp_path / "DB-1" / "r1" / "prompt.txt").read_text() == prompts[0]
    assert json.loads((tmp_path / "DB-1" / "result.json").read_text()) == result


def test_judge_loop_returns_last_take_when_budget_ends(tmp_path, monkeypatch):
    monkeypatch.setattr(baseline, "first_take", lambda row, d, pool, backend, log: _take(row["shot_id"], 0, d))
    monkeypatch.setattr(baseline, "generate_with_one_retry", lambda prompt, sid, k, d, backend, log: _take(sid, k, d))
    monkeypatch.setattr(baseline, "judge", lambda video, sha, original, cache: (False, ["blurry"], 0.03))
    monkeypatch.setattr(baseline, "rewrite", lambda original, current, problems, cwd: current + " Sharp.")
    result = baseline.run_shot_judge({"shot_id": "DB-2", "prompt": "A man waits."}, tmp_path, takes=3, log=lambda m: None)
    assert result["status"] == "budget" and result["output_round"] == 2
    assert result["rounds"][2]["prompt"] == "A man waits. Sharp. Sharp."
