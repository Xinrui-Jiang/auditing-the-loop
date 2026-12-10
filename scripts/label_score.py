"""Score the panel against the hand labels (scripts/label_page.py).
For every labelled item the human answer (met / not met / cannot tell) is compared with the panel's status.
Reported per checklist family: how many of the panel's failures the human also fails (precision), how many of the
human's failures the panel fails (recall), and the same for blocking items; then the take level: the panel's
release decision against the human's "usable" mark.
Usage: python scripts/label_score.py label_answers.json [more files, one per labelling pass]"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from auditloop.config import RUNS
from auditloop.schemas import FeedbackSheet


def main(files: list[str]) -> None:
    key = {}
    for path in sorted((RUNS / "labels").glob("key_*.json")):
        key |= json.loads(path.read_text())
    c, take = Counter(), Counter()
    rows = []
    for f in files:
        for take_id, answer in json.loads(Path(f).read_text()).items():
            meta = key.get(take_id)
            if meta is None or not answer.get("items"):
                continue
            sheet = FeedbackSheet.model_validate_json(Path(meta["sheet"]).read_text())
            blocking = {v.item_id for v in sheet.blocking()}
            status = {v.item_id: v.status for v in sheet.verdicts}
            for item_id, human in answer["items"].items():
                if human == "unsure" or item_id not in status:
                    c[(item_id[0], "human cannot tell")] += human == "unsure"
                    continue
                panel_fail, human_fail, fam = status[item_id] == "fail", human == "fail", item_id[0]
                c[(fam, "n")] += 1
                c[(fam, "panel fail")] += panel_fail
                c[(fam, "human fail")] += human_fail
                c[(fam, "both fail")] += panel_fail and human_fail
                c[(fam, "agree")] += panel_fail == human_fail
                c[(fam, "blocking")] += item_id in blocking
                c[(fam, "blocking and human fail")] += item_id in blocking and human_fail
                rows.append({"take": take_id, **meta, "item": item_id, "panel": status[item_id], "blocking": item_id in blocking, "human": human})
            released, usable = not blocking, bool(answer.get("usable"))
            take[("released" if released else "blocked", "usable" if usable else "not usable")] += 1
    ratio = lambda a, b: f"{a}/{b}" + (f" ({a / b:.0%})" if b else "")
    for fam in "ABC":
        if not c[(fam, "n")]:
            continue
        print(f"family {fam}: {c[(fam, 'n')]} items labelled; agreement {ratio(c[(fam, 'agree')], c[(fam, 'n')])}; "
              f"panel failures confirmed by the human {ratio(c[(fam, 'both fail')], c[(fam, 'panel fail')])}; "
              f"human failures found by the panel {ratio(c[(fam, 'both fail')], c[(fam, 'human fail')])}; "
              f"blocking items confirmed {ratio(c[(fam, 'blocking and human fail')], c[(fam, 'blocking')])}; cannot tell {c[(fam, 'human cannot tell')]}")
    print("takes (panel decision, human mark):", {f"{a}, {b}": n for (a, b), n in take.items()})
    out = RUNS / "labels" / "scores.json"
    out.write_text(json.dumps({"counts": {f"{k[0]}|{k[1]}": v for k, v in c.items()}, "takes": {f"{a}|{b}": n for (a, b), n in take.items()}, "rows": rows}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
