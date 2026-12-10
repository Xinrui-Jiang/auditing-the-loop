"""The re-roll arm: verify takes of the original prompt in order and stop at the first
take that passes, or after five. Missing takes are generated. Shots run side by side; a rerun skips what exists.

The checklist comes from the harness run of the same shot. The first take is verified by the harness run first
(the readings are then in the cache), so this script waits for that sheet before it starts on a shot.
Usage: python scripts/rerolls_until_pass.py <run> <raw_pool> <backend> shot...
Results in runs/pool_<run>/<shot>/s<k>/."""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor

from auditloop.cache import Cache
from auditloop.config import CACHE_DIR, RUNS, TAKES_PER_SHOT, prompt_rows
from auditloop.loop import generate_with_one_retry, remove_overlay_text, verify_take
from auditloop.schemas import Checklist, FeedbackSheet, Take


def main() -> None:
    run, raw_pool, backend, shots = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    rows = prompt_rows()
    log = lambda m: print(m, flush=True)

    def shot(sid: str) -> str:
        first_sheet = RUNS / run / sid / "rounds" / "0" / "sheet.json"
        while not first_sheet.exists():  # the harness verifies the shared first take; wait for it
            time.sleep(15)
        checklist = Checklist.model_validate_json((RUNS / run / sid / "checklist.json").read_text())
        cache, counts = Cache(CACHE_DIR), []
        for k in range(TAKES_PER_SHOT):
            src, d = RUNS / raw_pool / sid / f"s{k}", RUNS / f"pool_{run}" / sid / f"s{k}"
            if not (src / "take.json").exists():
                src.mkdir(parents=True, exist_ok=True)
                take = generate_with_one_retry(rows[sid]["prompt"], sid, k, src, backend, log)
                (src / "take.json").write_text(take.model_dump_json(indent=1))
            if not (d / "sheet.json").exists():
                d.mkdir(parents=True, exist_ok=True)
                (d / "take.mp4").write_bytes((src / "take.mp4").read_bytes())
                take = Take.model_validate_json((src / "take.json").read_text()).model_copy(update={"path": str(d / "take.mp4"), "round": 0})
                take, _, _ = remove_overlay_text(take, d, cache)
                verify_take(take, checklist, {}, d, cache)
            counts.append(len(FeedbackSheet.model_validate_json((d / "sheet.json").read_text()).blocking()))
            log(f"{sid} re-roll take {k + 1}: {counts[-1]} blocking")
            if counts[-1] == 0:
                break
        return f"{sid}: re-rolls {counts}; first passing take: {len(counts) if counts[-1] == 0 else 'none in ' + str(len(counts))}"

    def safe(sid: str) -> str:
        try:
            return shot(sid)
        except Exception as e:  # one shot must not stop the others
            return f"{sid}: STOPPED {type(e).__name__}: {str(e)[:300]}"

    with ThreadPoolExecutor(5) as ex:
        for line in ex.map(safe, shots):
            log(line)


if __name__ == "__main__":
    main()
