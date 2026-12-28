"""Tiny in-process job runner (thread pool) so slow local-LLM work never blocks HTTP requests."""
from __future__ import annotations

import logging
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from .config import get_settings

log = logging.getLogger("skillbridge.jobs")
_pool: ThreadPoolExecutor | None = None
_jobs: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()
MAX_JOBS = 500


def _get_pool() -> ThreadPoolExecutor:
    global _pool
    if _pool is None:
        _pool = ThreadPoolExecutor(max_workers=get_settings().workers, thread_name_prefix="rag-job")
    return _pool


def submit(kind: str, fn: Callable[[Callable[[str], None]], Any]) -> str:
    job_id = uuid.uuid4().hex
    with _lock:
        if len(_jobs) >= MAX_JOBS:  # drop the oldest finished jobs
            for jid, j in sorted(_jobs.items(), key=lambda kv: kv[1]["created"]):
                if j["status"] in {"done", "error"}:
                    _jobs.pop(jid, None)
                if len(_jobs) < MAX_JOBS * 0.8:
                    break
        _jobs[job_id] = {"id": job_id, "kind": kind, "status": "queued", "steps": [], "result": None, "error": None, "created": time.time()}

    def step(name: str) -> None:
        with _lock:
            _jobs[job_id]["steps"].append(name)

    def runner() -> None:
        with _lock:
            _jobs[job_id]["status"] = "running"
        try:
            res = fn(step)
            with _lock:
                _jobs[job_id].update(status="done", result=res)
        except Exception as exc:
            log.error("job %s failed: %s\n%s", job_id, exc, traceback.format_exc())
            with _lock:
                _jobs[job_id].update(status="error", error=str(exc))

    _get_pool().submit(runner)
    return job_id


def get(job_id: str) -> dict[str, Any] | None:
    with _lock:
        j = _jobs.get(job_id)
        return dict(j, steps=list(j["steps"])) if j else None
