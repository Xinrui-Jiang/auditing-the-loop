#!/usr/bin/env python3
"""Validate a checklist written by the write-checklist skill. Standard library only.
Usage, from the shot folder:  python3 check_checklist.py out/checklist.json [shot.json]
Prints ERROR and WARN lines, then OK or FAILED. Exit code 1 when any ERROR exists."""
import json, re, sys
from itertools import combinations
from pathlib import Path

# check id: (kind, default priority, other priorities allowed without an advisory mark)
TABLE = {"A1": ("must", "critical", ()), "A2": ("must", "critical", ()), "A3": ("must", "major", ()),
         "A4": ("must_not", "critical", ("major",)), "A5": ("premise", "major", ()), "A6": ("must", "minor", ()),
         "B1": ("must_not", "minor", ("major",)), "B2": ("must_not", "minor", ()), "B3": ("must_not", "major", ()),
         "B4": ("must_not", "major", ()), "B5": ("must", "minor", ()), "B6": ("must", "info", ()),
         "B7": ("must_not", "minor", ()), "C1": ("must", "major", ()), "C2": ("must", "major", ()),
         "C3": ("must", "minor", ()), "C4": ("must", "minor", ()), "C5": ("must", "minor", ()), "C6": ("must", "info", ())}
COUNT = {"A1": 1, "A4": 3, "A6": 1, "B1": 1, "B2": 2, "B3": 1, "B4": 1, "B5": 1, "B6": 1, "B7": 1, "C1": 1, "C2": 1}  # exact
ADVISORY = ("interpretive", "background_text", "weak_basis")  # advisory items have priority minor or info: they never block
NEEDS_BASIS = ("A1", "A2", "A3", "A5", "C1", "C3", "C4", "C5")
ONE_EVENT = ("A2", "A3", "A5", "C3", "C5")  # two of these may not quote the same script text
MIN_ITEMS, MAX_ITEMS = 8, 24  # the bounds auditloop/analyser.py already uses


def norm(s):
    return " ".join(s.split()).lower()


def main(path, shot_path="shot.json"):
    c, shot = json.loads(Path(path).read_text()), json.loads(Path(shot_path).read_text())
    script, items, err, warn = norm(shot["script"]), c.get("items", []), [], []
    bad = lambda cond, msg: err.append(msg) if cond else None
    count = lambda cid: sum(i.get("check_id") == cid for i in items)
    bad(not MIN_ITEMS <= len(items) <= MAX_ITEMS, f"{len(items)} items; expected {MIN_ITEMS} to {MAX_ITEMS}")
    ids = [str(i.get("id")) for i in items]
    bad(len(set(ids)) != len(ids), f"item ids are not unique: {sorted(x for x in set(ids) if ids.count(x) > 1)}")
    for i in items:
        cid, name, adv, pr = i.get("check_id"), i.get("id"), i.get("advisory"), i.get("priority")
        basis, p = i.get("basis") or [], i.get("params") or {}
        if cid not in TABLE or not re.fullmatch(rf"{cid}\.\d+", str(name)):
            err.append(f"{name}: check_id must be one of the 19 checks and the id must look like {cid}.1")
            continue
        kind, default, extra = TABLE[cid]
        bad(i.get("kind") != kind, f"{name}: kind must be {kind}")
        bad(adv not in (None, *ADVISORY), f"{name}: advisory must be null or one of {ADVISORY}")
        bad(adv in ADVISORY and pr not in ("minor", "info"), f"{name}: an advisory item needs priority minor")
        bad(not adv and pr != default and pr not in extra, f"{name}: priority {pr} is not allowed for {cid} (default {default}) without an advisory mark")
        bad(not basis and (cid in NEEDS_BASIS or (cid == "C2" and adv != "weak_basis")), f"{name}: basis is empty; quote the script text this item rests on")
        err += [f"{name}: basis quote is not in the script word for word: {q!r}" for q in basis if norm(q) not in script]
        bad(cid == "A1" and (p.get("line") != shot["line"] or not p.get("language")), f"{name}: params.line must equal the line in shot.json and params.language must be set")
        names = p.get("names")
        bad(cid == "A1" and (not isinstance(names, list) or any(not isinstance(n, str) or norm(n) not in norm(shot["line"]) for n in names)),
            f"{name}: params.names must list the personal names inside the line, as written; [] when there is none")
        lo, hi = p.get("target_interval") or (None, None)
        bad(cid == "C2" and (lo is None or not 0 <= lo <= hi <= 4 or hi - lo > 2), f"{name}: params.target_interval must be [lo, hi], 0 <= lo <= hi <= 4, at most 2 wide")
        bad(cid == "C1" and "cues:" in i.get("text", ""), f"{name}: describe the emotion in a sentence; do not list keyword cues")
    err += [f"{cid}: expected {n} item(s), found {count(cid)}" for cid, n in COUNT.items() if count(cid) != n]
    bad(sum(i.get("check_id") == "B2" and i.get("advisory") == "background_text" for i in items) != 1,
        "B2: exactly one B2 item (the background-text item) must carry advisory background_text")
    for a, b in combinations([i for i in items if i.get("check_id") in ONE_EVENT], 2):
        same = [qa for qa in a.get("basis") or [] for qb in b.get("basis") or [] if norm(qa) in norm(qb) or norm(qb) in norm(qa)]
        bad(same, f"{a.get('id')} and {b.get('id')} quote the same script text ({same[:1]}); one event is one item")
    for note in c.get("conflicts", []):  # a reading that no item checks is not enforced
        if note.startswith("SCRIPT QUESTION"):
            named = re.findall(r"checked by ([ABC]\d\.\d+)", note)
            bad(not named, f"this SCRIPT QUESTION note does not say which item checks the reading; end it with 'checked by <item id>': {note[:80]!r}")
            err += [f"SCRIPT QUESTION note names {x}, which is not an item of this checklist" for x in named if x not in ids]
    quoted = [norm(q) for i in items for q in i.get("basis") or []]
    quoted += [norm(q) for note in c.get("conflicts", []) for q in re.findall(r'"([^"]+)"', note)]
    for sentence in (s for line in shot["script"].splitlines() for s in re.split(r"(?<=[.!?…])\s+", line.strip())):
        t = norm(sentence).strip("()")
        if t and t != norm(shot["speaker"]) and not any(q in t or t in q for q in quoted):
            warn.append(f"script text is not covered by an item or a NOT CHECKED note: {sentence!r}")
    print("\n".join([f"ERROR {e}" for e in err] + [f"WARN {w}" for w in warn] + ["FAILED" if err else "OK"]))
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
