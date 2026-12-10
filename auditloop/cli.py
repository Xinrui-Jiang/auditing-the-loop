"""Command line: run the harness, or the judge baseline, on one or more shots."""
from __future__ import annotations

from pathlib import Path

import typer

from .config import PROMPT_SET_30, RUNS, TAKES_PER_SHOT, prompt_rows

app = typer.Typer(add_completion=False, help="Auditing the Loop: an agent harness that verifies and repairs generated video.")


@app.command()
def run(shot: list[str] = typer.Option(..., help="shot ids, e.g. DB-16"), takes: int = TAKES_PER_SHOT, out: Path = RUNS / "main",
        pool: Path = RUNS / "pool", prompt_set: Path = PROMPT_SET_30) -> None:
    """Run the harness: at most `takes` videos per shot; a first take in the pool is reused when there is one."""
    from .loop import run_shot
    rows = prompt_rows(prompt_set)
    for sid in shot:
        trajectory = run_shot(rows[sid], out, takes, pool)
        typer.echo(f"{sid}: {trajectory.status} at round {trajectory.output_round}; rounds {len(trajectory.rounds)}; "
                   f"cost ${sum(r.cost_usd for r in trajectory.rounds):.2f}")


@app.command()
def judge(shot: list[str] = typer.Option(..., help="shot ids"), takes: int = TAKES_PER_SHOT, out: Path = RUNS / "judge",
          pool: Path = RUNS / "pool", prompt_set: Path = PROMPT_SET_30) -> None:
    """Baseline: one judge and a rewrite of the latest prompt; no checklist, panel, labels or trajectory."""
    from .judge_baseline import run_shot_judge
    rows = prompt_rows(prompt_set)
    for sid in shot:
        r = run_shot_judge(rows[sid], out, takes, pool)
        typer.echo(f"{sid}: {r['status']} at round {r['output_round']}; cost ${sum(x['cost_usd'] for x in r['rounds']):.2f}")


if __name__ == "__main__":
    app()
