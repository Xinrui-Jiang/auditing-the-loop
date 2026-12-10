"""Let the Analyser agent write the checklists of some shots into a run folder, a few sessions at a time.
Usage: python scripts/write_checklists.py runs/main DB-38 DB-16 ...   (no shot ids: all 30)"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from auditloop import analyser
from auditloop.config import PROMPT_SET_30, ROOT
from auditloop.split import assert_frozen


def main(out: str, shots: list[str]) -> None:
    rows = [json.loads(l) for l in PROMPT_SET_30.open()]
    rows = [r for r in rows if not shots or r["shot_id"] in shots]
    assert_frozen([r["shot_id"] for r in rows])

    def one(row: dict) -> str:
        shot_dir = ROOT / out / row["shot_id"]
        if (shot_dir / "checklist.json").exists():
            return f"{row['shot_id']}: already written"
        try:
            cl = analyser.write_checklist(row, shot_dir)
        except Exception as e:
            return f"{row['shot_id']} STOPPED: {type(e).__name__}: {str(e)[:300]}"
        notes = [c for c in cl.conflicts if not c.startswith("NOT CHECKED")]
        return f"{row['shot_id']}: {len(cl.items)} items; notes {notes}"

    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(one, rows):
            print(line, flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
