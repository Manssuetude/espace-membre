"""Registry and runner for scheduled jobs.

One Vercel cron calls /api/v1/cron/tick; the tick runs every registered job. Features that need
to act on a date (reminders, expiries, alerts) register a function here instead of adding a cron
entry and an endpoint each.

Constraints that shape the design (Vercel Hobby plan, the one this project runs on):
  - a cron runs at most once a day, at any minute of its hour (up to 59 minutes late)
  - so jobs work on "what is due now", never on an exact minute, and must be idempotent:
    running a job twice, or late, must not mail anyone twice (keep a sent marker on the row).
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# A job receives the database session and the current time (naive UTC, like the rest of the
# models) and returns an optional JSON-serialisable summary.
JobFunction = Callable[[Session, datetime], Optional[Dict[str, Any]]]

_JOBS: Dict[str, JobFunction] = {}


class UnknownJob(KeyError):
    pass


@dataclass(frozen=True)
class JobOutcome:
    ok: bool
    detail: Optional[Dict[str, Any]]
    error: Optional[str]


def cron_job(name: str) -> Callable[[JobFunction], JobFunction]:
    """Register a function as a scheduled job under a unique name."""

    def decorator(func: JobFunction) -> JobFunction:
        if name in _JOBS:
            raise ValueError(f"Scheduled job '{name}' is already registered")
        _JOBS[name] = func
        return func

    return decorator


def run_jobs(db: Session, now: Optional[datetime] = None, only: Optional[str] = None) -> Dict[str, JobOutcome]:
    """Run every registered job (or just `only`), each isolated from the others.

    A job that raises is reported in its outcome and its transaction is rolled back, so the
    next job starts from a clean session."""
    if only is not None and only not in _JOBS:
        raise UnknownJob(only)

    now = now or datetime.utcnow()
    names = [only] if only else sorted(_JOBS)
    outcomes: Dict[str, JobOutcome] = {}
    for name in names:
        try:
            detail = _JOBS[name](db, now)
            outcomes[name] = JobOutcome(ok=True, detail=detail, error=None)
            logger.info("Scheduled job %s done: %s", name, detail)
        except Exception as exc:
            db.rollback()
            logger.error("Scheduled job %s failed", name, exc_info=True)
            outcomes[name] = JobOutcome(ok=False, detail=None, error=f"{type(exc).__name__}: {exc}")
    return outcomes
