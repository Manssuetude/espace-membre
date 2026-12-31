"""Status of a session, computed at read time in Paris time.

The Espace Bureau creates and cancels the sessions and computes their status at read time
(bureau.v_sessions, to come). The EM does the same and never writes public.sessions.status
back: the only stored fact it reads is the cancellation (status = 'cancelled').

Rule, with now in Europe/Paris:
- cancelled: status = 'cancelled' is stored;
- no date: the stored status (a v1 session not scheduled yet);
- completed: past its end (its end time, or the end of its day without one);
- ongoing: on its day, from its start time (or all day long with only an end time);
- upcoming: otherwise.

session_status() applies it to one session, status_expression() to a query, so a filter on
the status ("upcoming", "completed") gives the same answer as the screen.
"""
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, literal, or_

from app.models.session import Session

SESSION_TIMEZONE = ZoneInfo("Europe/Paris")

UPCOMING = "upcoming"
ONGOING = "ongoing"
COMPLETED = "completed"
CANCELLED = "cancelled"
STATUSES = (UPCOMING, ONGOING, COMPLETED, CANCELLED)


def paris_now(now: Optional[datetime] = None) -> datetime:
    """Now in Paris time (an aware datetime from anywhere is converted)."""
    if now is None:
        return datetime.now(SESSION_TIMEZONE)
    if now.tzinfo is None:
        return now.replace(tzinfo=SESSION_TIMEZONE)
    return now.astimezone(SESSION_TIMEZONE)


def session_status(session, now: Optional[datetime] = None) -> str:
    """Status of one session at the given moment (default: now, in Paris)."""
    if session.status == CANCELLED:
        return CANCELLED
    if session.date is None:
        return session.status or UPCOMING

    now = paris_now(now)
    today, current = now.date(), now.time().replace(tzinfo=None, microsecond=0)
    day: date = session.date

    if day < today:
        return COMPLETED
    if day > today:
        return UPCOMING
    # Today
    if session.end_time is not None and current > session.end_time:
        return COMPLETED
    if session.start_time is not None:
        return ONGOING if current >= session.start_time else UPCOMING
    return ONGOING if session.end_time is not None else UPCOMING


def status_expression(now: Optional[datetime] = None):
    """The same rule as a SQL expression on public.sessions, for filters and counts."""
    now = paris_now(now)
    today, current = now.date(), now.time().replace(tzinfo=None, microsecond=0)
    is_today = Session.date == today
    completed = or_(
        Session.date < today,
        and_(is_today, Session.end_time.isnot(None), Session.end_time < current),
    )
    ongoing = and_(
        is_today,
        or_(
            and_(Session.start_time.isnot(None), Session.start_time <= current),
            and_(Session.start_time.is_(None), Session.end_time.isnot(None)),
        ),
    )
    return case(
        (Session.status == CANCELLED, literal(CANCELLED)),
        (Session.date.is_(None), Session.status),
        (completed, literal(COMPLETED)),
        (ongoing, literal(ONGOING)),
        else_=literal(UPCOMING),
    )


def status_is(status: str, now: Optional[datetime] = None):
    """Filter: sessions whose computed status is the given one."""
    return status_expression(now) == status


def is_over(session, now: Optional[datetime] = None) -> bool:
    return session_status(session, now) == COMPLETED
