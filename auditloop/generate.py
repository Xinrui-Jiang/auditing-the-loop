"""Generation backend: send one prompt to OpenRouter's video API, wait for the result,
download it, and record the real cost. A refused or failed job raises GenerationError. A dropped network
connection is retried, and the job id is written to disk on submission so a paid job is never requested twice."""
from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from .cache import sha256_file, sha256_text
from .config import ASPECT_RATIO, DEFAULT_BACKEND, DURATION_S, GENERATION_BACKENDS, OPENROUTER_BASE, RESOLUTION, fal_key, openrouter_key
from .cost import fetch_generation_cost
from .schemas import Take

POLL_EVERY_S = 10
TIMEOUT_S = 600
COST_WAIT_S = 90  # the /generation record can lag the finished job by a minute
NETWORK_RETRIES = 5  # a reset connection must not lose a job that is already paid for


class GenerationError(RuntimeError):
    pass


def _get(url: str, headers: dict[str, str], timeout: float) -> httpx.Response:
    """GET with retries on dropped connections. Reading is safe to repeat. HTTP error statuses are returned as they are."""
    for attempt in range(NETWORK_RETRIES):
        try:
            return httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)
        except httpx.TransportError:
            if attempt == NETWORK_RETRIES - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def _submit(body: dict, headers: dict[str, str]) -> dict:
    """POST the job. Retried only when the connection was never made, so a job cannot be created twice."""
    for attempt in range(NETWORK_RETRIES):
        try:
            return httpx.post(f"{OPENROUTER_BASE}/videos", headers=headers, json=body, timeout=120).raise_for_status().json()
        except httpx.ConnectError:
            if attempt == NETWORK_RETRIES - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def _wait(poll_url: str, headers: dict[str, str], job_id: str, started: float) -> dict:
    while True:
        if time.time() - started > TIMEOUT_S:
            raise GenerationError(f"job {job_id}: no result after {TIMEOUT_S} s")
        time.sleep(POLL_EVERY_S)
        status = _get(poll_url, headers, 60).raise_for_status().json()
        if status["status"] == "completed":
            return status
        if status["status"] in ("failed", "cancelled", "expired"):
            raise GenerationError(f"job {job_id}: {json.dumps(status)[:500]}")


def estimated_cost(backend: str, duration_s: int, resolution: str) -> float:
    spec = GENERATION_BACKENDS[backend]
    return round(spec.usd_per_second[resolution] * duration_s, 4)


def _cost(job_id: str, key: str, backend: str, duration_s: int, resolution: str, out_dir: Path) -> float:
    """The billed cost from /generation. If the record has not appeared after COST_WAIT_S, the price-table
    estimate is used and the fact is written to cost_estimated.json so it is never mistaken for a billed number."""
    started = time.time()
    while True:
        try:
            return fetch_generation_cost(job_id, key).total_cost_usd
        except httpx.TransportError:
            pass  # try again below, within the same waiting window
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 404:
                raise
        if time.time() - started > COST_WAIT_S:
            estimate = estimated_cost(backend, duration_s, resolution)
            (out_dir / "cost_estimated.json").write_text(json.dumps({"job_id": job_id, "estimated_cost_usd": estimate,
                                                                     "reason": f"no /generation record after {COST_WAIT_S} s"}))
            return estimate
        time.sleep(5)


FAL_QUEUE = "https://queue.fal.run"
FAL_TIMEOUT_S = 1800  # jobs sent in parallel wait in fal's queue first


def _generate_fal(prompt: str, shot_id: str, round_: int, out_dir: Path, backend: str, duration_s: int, resolution: str) -> Take:
    """The same job through fal's queue API. fal reports no cost per request, so the cost is the price of the seconds.
    The endpoint takes no seed."""
    spec = GENERATION_BACKENDS[backend]
    headers = {"Authorization": f"Key {fal_key()}"}
    out_dir.mkdir(parents=True, exist_ok=True)
    path, job_file = out_dir / "take.mp4", out_dir / "job.json"
    started = time.time()
    if job_file.exists():  # a run stopped after submitting: pick the same job up again
        job = json.loads(job_file.read_text())
        if job["prompt_sha256"] != sha256_text(prompt):
            raise GenerationError(f"{out_dir}: job.json belongs to a different prompt")
    else:
        body = {"prompt": prompt, "duration": duration_s, "resolution": resolution, "aspect_ratio": ASPECT_RATIO, "audio": True}
        if "seedance" in spec.model:  # this endpoint names two inputs differently
            body = {"prompt": prompt, "duration": str(duration_s), "resolution": resolution, "aspect_ratio": ASPECT_RATIO, "generate_audio": True}
        response = httpx.post(f"{FAL_QUEUE}/{spec.model}", headers=headers, json=body, timeout=120)  # not retried: a job must not be created twice
        if response.status_code >= 400:
            raise GenerationError(f"fal refused the job: HTTP {response.status_code}: {response.text[:300]}")
        job = response.json()
        job.update(id=job["request_id"], prompt_sha256=sha256_text(prompt))
        job_file.write_text(json.dumps(job, indent=1))
    if not path.exists():
        while True:
            status = _get(job["status_url"], headers, 60)
            state = status.json().get("status") if status.status_code < 400 else "HTTP_ERROR"
            if state == "COMPLETED":
                break
            if state not in ("IN_QUEUE", "IN_PROGRESS"):
                job_file.unlink()  # the job is dead; a later call may submit a new one
                raise GenerationError(f"fal job {job['id']} ended with {state}: {status.text[:300]}")
            if time.time() - started > FAL_TIMEOUT_S:
                raise GenerationError(f"fal job {job['id']} did not finish in {FAL_TIMEOUT_S} s")
            time.sleep(POLL_EVERY_S)
        result = _get(job["response_url"], headers, 60)
        if result.status_code >= 400:
            job_file.unlink()
            raise GenerationError(f"fal job {job['id']} failed: HTTP {result.status_code}: {result.text[:300]}")
        path.write_bytes(_get(result.json()["video"]["url"], {}, 300).raise_for_status().content)
    return Take(shot_id=shot_id, round=round_, path=str(path), backend=backend, seed=None, duration_s=duration_s,
                resolution=resolution, aspect_ratio=ASPECT_RATIO, prompt_sha256=sha256_text(prompt), sha256=sha256_file(path),
                cost_usd=estimated_cost(backend, duration_s, resolution), request_id=job["id"], latency_s=round(time.time() - started, 1))


def generate(prompt: str, shot_id: str, round_: int, out_dir: Path, backend: str = DEFAULT_BACKEND,
             seed: int | None = None, duration_s: int = DURATION_S, resolution: str = RESOLUTION) -> Take:
    spec = GENERATION_BACKENDS[backend]
    lo, hi = spec.durations
    if not lo <= duration_s <= hi:
        raise GenerationError(f"{backend} supports {lo}-{hi} s, not {duration_s} s")
    if spec.transport == "fal":
        return _generate_fal(prompt, shot_id, round_, out_dir, backend, duration_s, resolution)
    key = openrouter_key()
    headers = {"Authorization": f"Bearer {key}"}
    out_dir.mkdir(parents=True, exist_ok=True)
    path, job_file = out_dir / "take.mp4", out_dir / "job.json"
    started = time.time()
    if job_file.exists():  # a run stopped after submitting: pick the same job up again
        job = json.loads(job_file.read_text())
        if job["prompt_sha256"] != sha256_text(prompt):
            raise GenerationError(f"{out_dir}: job.json belongs to a different prompt")
    else:
        body = {"model": spec.model, "prompt": prompt, "duration": duration_s, "resolution": resolution,
                "aspect_ratio": ASPECT_RATIO, "generate_audio": True}
        if seed is not None:
            body["seed"] = seed
        job = _submit(body, headers)
        job["prompt_sha256"] = sha256_text(prompt)
        job_file.write_text(json.dumps(job, indent=1))
    if not path.exists():
        poll_url = job["polling_url"] if job["polling_url"].startswith("http") else "https://openrouter.ai" + job["polling_url"]
        try:
            status = _wait(poll_url, headers, job["id"], started)
        except GenerationError:
            job_file.unlink()  # the job is dead; a later call may submit a new one
            raise
        urls = status.get("unsigned_urls")  # absent for some providers; the content endpoint always works
        url = urls[0] if urls else f"{OPENROUTER_BASE}/videos/{job['id']}/content?index=0"
        data = _get(url, headers if "openrouter.ai" in url else {}, 300).raise_for_status().content
        path.write_bytes(data)
    return Take(shot_id=shot_id, round=round_, path=str(path), backend=backend, seed=seed, duration_s=duration_s,
                resolution=resolution, aspect_ratio=ASPECT_RATIO, prompt_sha256=sha256_text(prompt),
                sha256=sha256_file(path), cost_usd=_cost(job["id"], key, backend, duration_s, resolution, out_dir),
                request_id=job["id"], latency_s=round(time.time() - started, 1))
