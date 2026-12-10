# Auditing the Loop

Trajectory-aware agentic verification for video generation: a harness around a black-box video generator that checks
every generated take of a short-drama shot against a checklist, repairs the prompt, and hands the shot to a person when
repair fails.

Project page with videos: https://xinrui-jiang.github.io/auditing-the-loop/

## What it does

For one shot (eight seconds, one spoken line, scripted actions, an emotion):

1. The **Analyser**, a Claude Code agent with two skills (`.claude/skills/`), writes a checklist of about 20 items from the
   script. The checklist is frozen for the rest of the loop.
2. The generator makes a take. A tool paints out overlay text such as garbled subtitles.
3. The **verifier panel** reads the take: one call of a video-language model per checklist family (script fidelity,
   rendering integrity, dramatic performance), twice. Tools decide what tools can: speech recognition for the spoken
   line, ffprobe and ffmpeg for format, cuts and freezes; a face model gives the acting check its measurements.
4. Every item gets a status and three labels on a feedback sheet: severity, uncertainty and fixability.
5. A take with no blocking item is read a third time and released. If every blocking item has resisted two revisions
   that aimed at it, or five takes are used, the shot is handed to a person with the best take and the open items.
   Otherwise the Analyser reads the whole trajectory and adds short guidance after the script; the script itself is
   never edited.

On 30 shots, with five videos per shot and the same first video, the harness delivers a passing video for 17 shots and
re-rolling the original prompt for 14; on the 15 test shots the counts are 9 and 6.

## Layout

| path | content |
|---|---|
| `auditloop/` | the harness: `analyser.py` (the agent), `generate.py`, `panel.py` and `verifier_io.py` (the verifier), `tools.py` and `face_tool.py`, `labels.py`, `loop.py`, `trajectory.py`, `report.py`, `judge_baseline.py`, `cli.py` |
| `.claude/skills/` | the two skills of the Analyser: `write-checklist` and `revise-prompt`, with their validators |
| `data/prompts/` | the 30 shots (`prompt_set_v2_30.jsonl`), the candidates they were selected from, manifests, scores, and the split into development and test shots |
| `data/sources/` | the lines taken from DramaBench, SEAM-Bench and FilmBench |
| `scripts/` | experiment drivers, result tables, figures, the project page, and the two scripts that build the prompt set |
| `tests/` | offline tests |

## Requirements

- macOS on Apple Silicon (the speech recogniser is `mlx-whisper`), Python 3.12, [uv](https://docs.astral.sh/uv/), `ffmpeg` and `ffprobe` on the PATH.
- The [Claude Code](https://claude.com/claude-code) command line, logged in: the Analyser runs as `claude -p`.
- An [OpenRouter](https://openrouter.ai) key for generation (Seedance 2.0 mini) and for the two readings of the verifier
  (Gemini 4 Carbon), and a Gemini API key for the third reading at 10 frames per second.

An eight-second take at 480p costs about $0.28, its two readings about $0.13, and the third reading about $0.13.

## Install

```bash
uv sync
uv run pytest -q
cp .env.example .env
```

Then write the keys into `.env`. Models, prices and loop constants are in `auditloop/config.py`.

## Run

The harness on some shots, at most five takes each:

```bash
uv run python scripts/run_shots.py harness --out runs/main --shots DB-63 SB-07
```

Output goes to `runs/main/<shot>/`: `checklist.json`, `trajectory.json`, one folder per take with the video, the
feedback sheet and the raw verdicts, the Analyser's files under `agent/`, `report.md`, and `handoff.json` when the shot
is handed off. A stopped run resumes with the same command. Shot ids are in `data/prompts/prompt_set_v2_30.jsonl`.

The re-roll arm for the same shots (takes of the original prompt, verified with the checklist of the run, until one
passes):

```bash
uv run python scripts/rerolls_until_pass.py main pool seedance-2.0-mini DB-63 SB-07
```

The judge baseline (one judge, one rewrite of the whole prompt, no checklist):

```bash
uv run python scripts/run_shots.py judge --out runs/judge --shots DB-63 SB-07
```

Tables, figures and the project page are computed from finished runs:

```bash
uv run python scripts/results.py
uv run python scripts/fig_passing_curve.py
uv run python scripts/build_site.py
```

`scripts/results.py` reads the run folders named in its `GROUPS` table. The recorded runs behind the reported numbers
are not in the repository (about 19 GB of video); the project page shows three of them take by take.

## Data

The 30 shots come from three public benchmarks, and every script is used word for word:
[DramaBench](https://github.com/IIIIQIIII/DramaBench) (22 shots),
[SEAM-Bench](https://huggingface.co/datasets/Jackyqq/SEAM-Bench) (3, CC BY-NC 4.0) and
[FilmBench](https://huggingface.co/datasets/skylenage/FilmBench) (5, Apache-2.0).
Rule filters keep a line when one speaker says one English line of 3 to 12 words on camera and the script itself states
the emotion and its intensity. A selection by rule-based scores, balanced over source, emotion and intensity, gives the
30 shots. Both steps are deterministic and use no model:

```bash
uv run python scripts/build_prompt_set_v2.py
uv run python scripts/select_prompt_subset.py
```

`data/prompts/split.json` lists the 15 development shots and holds the hash of the skill files as they were frozen
before the test shots were run; `scripts/run_shots.py` refuses to run a test shot when the skill files differ.
