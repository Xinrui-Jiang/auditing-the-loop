#!/usr/bin/env python3
"""Validate a decision written by the revise-prompt skill. Standard library only.
Usage, from the shot folder:  python3 check_decision.py out/decision_r1.json
Prints the size of the composed prompt and the changes against the parent round, then ERROR and WARN lines,
then OK or FAILED. Exit code 1 when any ERROR exists. The harness runs the same script before it generates."""
import json, re, sys
from pathlib import Path

MAX_SENTENCES, MAX_WORDS, MAX_SENTENCE_WORDS = 4, 80, 30  # two revisions, two sentences each, about 20 words a sentence
MAX_CHANGES = 2          # sentences added or replaced in one round, so that an effect can be traced to its cause
MAX_RATIONALE_WORDS = 80
BANNED = [(r"\b[ABC][1-7](\.\d+)?\b", "a check id"), (r"0\s*(-|–|to)\s*4|\bscale\b|\b(intensity|level)\s+\d", "the rating scale"),
          (r"\b(480p|720p|9:16)\b", "a technical spec"), (r"\d\d:\d\d|\b\d+(\.\d+)?[- ]?(sec|seconds?)\b", "a time code"),
          (r'["“”{}]', "quoted speech (never restate the line)"),
          (r"(?i)\b(checklist|verifier|script spans?|verbatim|lip[- ]?sync|feedback sheet|round \d)\b", "an internal term")]
NEG = r"\b(no|not|never|without|avoid|don't|do not)\b"
SOFT = [(r"(?i)\b(remembers?|memory|memories|recalls?|thinks?|reali[sz]es?|feels?|imagines?)\b", "an inner state; say what the camera sees"),
        (rf"(?i){NEG}.*{NEG}", "two negations in one sentence")]


def norm(s):
    return " ".join(s.split())


def main(path):
    d, shot = json.loads(Path(path).read_text()), json.loads(Path("shot.json").read_text())
    err, warn = [], []
    bad = lambda cond, msg: err.append(msg) if cond else None
    k, action, parent, g = d.get("after_round"), d.get("action"), d.get("parent_round"), d.get("guidance")
    if not isinstance(k, int) or not isinstance(parent, int) or not 0 <= parent <= k or not Path(f"rounds/{parent}/sheet.json").exists():
        print(f"ERROR parent_round must be a verified round between 0 and after_round ({k})\nFAILED")
        return 1
    if not isinstance(g, list) or not all(isinstance(s, str) and s.strip() for s in g):
        print("ERROR guidance must be a list of sentences (an empty list is allowed)\nFAILED")
        return 1
    bad(action not in ("revise", "none"), "action must be revise, or none when no take is left")
    bad(not isinstance(d.get("best_round"), int) or not 0 <= d["best_round"] <= k, "best_round must be a verified round between 0 and after_round")
    bad(d.get("n_samples", 1) != 1, "n_samples must be 1")
    parent_g = json.loads(Path(f"rounds/{parent}/guidance.json").read_text())
    parent_f, framing = json.loads(Path(f"rounds/{parent}/framing.json").read_text()), d.get("framing")
    conflict = "HEADER CONFLICT" in json.dumps(json.loads(Path("checklist.json").read_text()).get("conflicts", []))
    bad(framing is not None and not (isinstance(framing, str) and framing.strip()), "framing must be null or one sentence")
    bad(bool(framing) and not conflict, "framing is allowed only when checklist.json has a HEADER CONFLICT note")
    added, removed = [s for s in g if s not in parent_g], [s for s in parent_g if s not in g]
    changes, words = max(len(added), len(removed)) + (framing != parent_f), sum(len(s.split()) for s in g)
    bad(action == "none" and changes, f"action none must return the guidance of round {parent} unchanged")
    bad(action == "revise" and not 1 <= changes <= MAX_CHANGES, f"revise needs 1 to {MAX_CHANGES} changed sentences; found {changes}")
    bad(len(g) > MAX_SENTENCES or words > MAX_WORDS, f"guidance has {len(g)} sentences and {words} words; the limits are {MAX_SENTENCES} and {MAX_WORDS}. Remove or merge a sentence.")
    for s in g + ([framing] if isinstance(framing, str) else []):
        bad(len(s.split()) > MAX_SENTENCE_WORDS, f"sentence over {MAX_SENTENCE_WORDS} words: {s!r}")
        err += [f"guidance contains {why}: {s!r}" for rx, why in BANNED if re.search(rx, s)]
        warn += [f"guidance contains {why}: {s!r}" for rx, why in SOFT if re.search(rx, s)]
    status = {v["item_id"]: v["status"] for v in json.loads(Path(f"rounds/{parent}/sheet.json").read_text())["verdicts"]}
    targets = d.get("targets") or []
    err += [f"target {t} is not a checklist item" for t in targets if t not in status]
    err += [f"target {t} already passes in round {parent}" for t in targets if status.get(t) == "pass"]
    bad(action == "revise" and not targets, "revise needs at least one target item")
    n_rationale = len(str(d.get("rationale") or "").split())
    bad(not 1 <= n_rationale <= MAX_RATIONALE_WORDS, f"rationale has {n_rationale} words; write 1 to {MAX_RATIONALE_WORDS}")
    bad(len(d.get("lessons") or []) > 2, "at most 2 lessons")
    base = shot["base_prompt"].rstrip()
    if framing:  # the framing sentence replaces the camera words of the header line
        header, rest = base.split("\n", 1)
        base = f"{header.split(',')[0]}. {framing}\n{rest}"
    prompt = base + ("\n" + " ".join(g) if g else "")
    err += [f"script span missing from the composed prompt: {s!r}" for s in shot["script_spans"] if norm(s) not in norm(prompt)]
    print(f"prompt: {len(prompt.split())} words = base {len(shot['base_prompt'].split())} + guidance {words}")
    if framing != parent_f:
        print(f"framing: {parent_f!r} -> {framing!r}")
    print("\n".join([f"added: {s}" for s in added] + [f"removed: {s}" for s in removed] + [f"ERROR {e}" for e in err]
                    + [f"WARN {w}" for w in warn] + ["FAILED" if err else "OK"]))
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
