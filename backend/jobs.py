"""Database-backed job queue.

The API only *enqueues* work (a row in `jobs`); `worker.py` (or the embedded worker thread when
EMBEDDED_WORKER=true) picks jobs up, so heavy model inference never runs inside the API process and
queued work survives restarts. Works on SQLite and Postgres; no Redis needed.

Rules
- At most one *queued* job per (claim, kind): enqueueing again while one waits is a no-op.
- A claim never has two jobs of the same kind *running* at once (safe with several workers).
- A job left `running` longer than JOB_STALE_MINUTES (worker crashed) is re-queued, up to JOB_MAX_ATTEMPTS.
"""
import logging
import os
import socket
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Optional

from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session, aliased

from config import settings
from db.models import (JOB_DONE, JOB_FAILED, JOB_QUEUED, JOB_RUNNING, STATUS_FAILED, STATUS_PROCESSING, Claim,
                       Job)
from db.session import SessionLocal

log = logging.getLogger("jobs")

KIND_PIPELINE = "pipeline"
KIND_EMAIL = "email"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _handlers() -> Dict[str, Callable[[str], None]]:
    # Imported lazily: the API process should not import torch/ultralytics just to enqueue.
    from agent.emailer import send_decision_email
    from agent.pipeline import run_pipeline

    return {KIND_PIPELINE: run_pipeline, KIND_EMAIL: send_decision_email}


def default_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{threading.get_ident()}"


# ---------------------------------------------------------------- API side

def enqueue(db: Session, kind: str, claim_id: str) -> Job:
    """Add a job to the caller's transaction (the caller commits, so claim update + job are atomic)."""
    waiting = db.scalars(
        select(Job).where(Job.claim_id == claim_id, Job.kind == kind, Job.status == JOB_QUEUED)
    ).first()
    if waiting is not None:
        return waiting
    job = Job(kind=kind, claim_id=claim_id, status=JOB_QUEUED)
    db.add(job)
    return job


def job_state(db: Session, claim_id: str, kind: str = KIND_PIPELINE) -> Optional[str]:
    """'running', 'queued' or None. Running wins: a queued re-run behind a running job is still 'running'."""
    states = set(db.scalars(
        select(Job.status).where(Job.claim_id == claim_id, Job.kind == kind,
                                 Job.status.in_((JOB_QUEUED, JOB_RUNNING)))
    ).all())
    return JOB_RUNNING if JOB_RUNNING in states else (JOB_QUEUED if states else None)


def queued_count(db: Session) -> int:
    return len(db.scalars(select(Job.id).where(Job.status == JOB_QUEUED)).all())


# ---------------------------------------------------------------- worker side

def _claim_next(db: Session, worker_id: str) -> Optional[Job]:
    busy = aliased(Job)
    candidates = db.scalars(
        select(Job.id)
        .where(Job.status == JOB_QUEUED,
               ~exists().where(busy.claim_id == Job.claim_id, busy.kind == Job.kind, busy.status == JOB_RUNNING))
        .order_by(Job.created_at, Job.id)
        .limit(5)
    ).all()
    for job_id in candidates:
        # Conditional update = atomic "take" even with several workers polling the same table
        res = db.execute(
            update(Job).where(Job.id == job_id, Job.status == JOB_QUEUED)
            .values(status=JOB_RUNNING, locked_by=worker_id, started_at=_now(), attempts=Job.attempts + 1)
        )
        db.commit()
        if res.rowcount == 1:
            return db.get(Job, job_id)
    return None


def _finish(job_id: int, status: str, error: Optional[str] = None) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if job is not None:
            job.status, job.error, job.finished_at = status, error, _now()
            if status == JOB_QUEUED:              # put back (interrupted): do not count the attempt
                job.attempts = max(0, job.attempts - 1)
                job.started_at = job.finished_at = job.locked_by = None
            db.commit()
    finally:
        db.close()


def run_once(worker_id: Optional[str] = None) -> bool:
    """Take one job and run it. Returns False when the queue had nothing runnable."""
    worker_id = worker_id or default_worker_id()
    db = SessionLocal()
    try:
        job = _claim_next(db, worker_id)
        if job is None:
            return False
        job_id, kind, claim_id = job.id, job.kind, job.claim_id
    finally:
        db.close()

    handler = _handlers().get(kind)
    if handler is None:
        _finish(job_id, JOB_FAILED, f"unknown job kind '{kind}'")
        return True
    log.info("job %s: %s for claim %s", job_id, kind, claim_id)
    try:
        handler(claim_id)
    except KeyboardInterrupt:
        _finish(job_id, JOB_QUEUED)               # worker stopped mid-job: someone else can take it
        raise
    except Exception as exc:                      # handlers normally record their own failures
        log.exception("job %s failed", job_id)
        _finish(job_id, JOB_FAILED, f"{type(exc).__name__}: {exc}")
        return True
    _finish(job_id, JOB_DONE)
    return True


def drain(max_jobs: int = 1000) -> int:
    """Run jobs until the queue is empty (used by tests and one-off scripts)."""
    n = 0
    while n < max_jobs and run_once():
        n += 1
    return n


def recover() -> None:
    """Re-queue jobs whose worker died, and give stuck 'processing' claims a job again."""
    db = SessionLocal()
    try:
        cutoff = _now() - timedelta(minutes=settings.JOB_STALE_MINUTES)
        stale = db.scalars(select(Job).where(Job.status == JOB_RUNNING, Job.started_at < cutoff)).all()
        for job in stale:
            if job.attempts < settings.JOB_MAX_ATTEMPTS:
                log.warning("re-queueing stale job %s (%s, claim %s)", job.id, job.kind, job.claim_id)
                job.status, job.locked_by, job.started_at = JOB_QUEUED, None, None
            else:
                job.status, job.finished_at = JOB_FAILED, _now()
                job.error = "worker stopped responding"
                claim = db.get(Claim, job.claim_id)
                if job.kind == KIND_PIPELINE and claim is not None and claim.status == STATUS_PROCESSING:
                    claim.status = STATUS_FAILED
                    claim.message = "Processing did not finish (the worker stopped). Add photos to try again."
        db.commit()

        # Claims created before the queue existed (or whose job row was lost) would wait forever
        active = select(Job.id).where(Job.claim_id == Claim.id, Job.kind == KIND_PIPELINE,
                                      Job.status.in_((JOB_QUEUED, JOB_RUNNING)))
        orphans = db.scalars(select(Claim.id).where(Claim.status == STATUS_PROCESSING, ~active.exists())).all()
        for claim_id in orphans:
            log.warning("claim %s was processing without a job; queueing it", claim_id)
            enqueue(db, KIND_PIPELINE, claim_id)
        db.commit()
    finally:
        db.close()


def work_forever(stop: threading.Event, worker_id: Optional[str] = None) -> None:
    worker_id = worker_id or default_worker_id()
    log.info("worker %s started", worker_id)
    last_recover = 0.0
    while not stop.is_set():
        if time.monotonic() - last_recover > 60:
            try:
                recover()
            except Exception:
                log.exception("recovery sweep failed")
            last_recover = time.monotonic()
        try:
            did_work = run_once(worker_id)
        except Exception:                         # DB hiccup etc.: keep the worker alive
            log.exception("worker loop error")
            did_work = False
        if not did_work:
            stop.wait(settings.WORKER_POLL_SECONDS)
    log.info("worker %s stopped", worker_id)
