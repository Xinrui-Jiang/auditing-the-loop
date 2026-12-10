"""Generate re-roll takes of the original prompt into a pool, many at once, without verifying them.
scripts/rerolls_until_pass.py then finds the takes and only verifies. A rerun skips takes that exist and
picks up jobs that were already submitted.
Usage: python scripts/prefetch_rerolls.py <pool> <backend> <first_k> <last_k> <workers> shot..."""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from auditloop.config import RUNS, prompt_rows
from auditloop.loop import generate_with_one_retry


def main() -> None:
    pool, backend, first, last, workers = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    shots = sys.argv[6:]
    rows = prompt_rows()

    def job(arg: tuple[str, int]) -> str:
        sid, k = arg
        d = RUNS / pool / sid / f"s{k}"
        if (d / "take.json").exists():
            return f"{sid} s{k}: exists"
        d.mkdir(parents=True, exist_ok=True)
        try:
            take = generate_with_one_retry(rows[sid]["prompt"], sid, k, d, backend, lambda m: print(m, flush=True))
        except Exception as e:  # one failed take must not stop the others; a rerun tries it again
            return f"{sid} s{k}: FAILED {type(e).__name__}: {str(e)[:200]}"
        (d / "take.json").write_text(take.model_dump_json(indent=1))
        return f"{sid} s{k}: done in {take.latency_s}s"

    with ThreadPoolExecutor(workers) as ex:
        for line in ex.map(job, [(s, k) for k in range(first, last + 1) for s in shots]):
            print(line, flush=True)


if __name__ == "__main__":
    main()
