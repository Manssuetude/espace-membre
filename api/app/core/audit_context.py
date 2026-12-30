"""Author, app and reason of the EM's writes, for the audit trigger of the EB (EM-084).

The EB traces some tables of public (users, commission_members, session_attendances,
guest_decisions) with the trigger bureau.audit_row(), which fills bureau.audit_log. It
reads three settings of the transaction, the way the API of the EB sets them:

    app.actor_user_id : public.users.id of the author (empty = system)
    app.name          : 'em', 'eb' or 'system'
    app.reason        : reason of the change, when the action has one

This module sets them for every transaction of every SQLAlchemy Session of the EM, in
one place: the "after_begin" event of the Session class. The values live in
session.info (one Session per request, closed at its end); the event sends them with
set_config(name, value, true), so:
- they only hold for the current transaction: PostgreSQL drops them at COMMIT or
  ROLLBACK, before the connection goes back to the pool (ours or the transaction pooler
  of Supabase). A request never sees the author of another one;
- after a commit, the next transaction of the same request gets them again from
  session.info;
- a write without a user (cron, invitation link) gets an empty author.

Never use set_config(..., false) nor SET without LOCAL here: the value would stay on the
connection and leak into the next request served by it.
"""
from typing import Optional

from sqlalchemy import event, text
from sqlalchemy.orm import Session

APP_NAME = "em"
_ACTOR = "audit_actor_user_id"
_REASON = "audit_reason"

_SET_CONFIG = text(
    "SELECT set_config('app.name', :app, true), "
    "set_config('app.actor_user_id', :actor, true), "
    "set_config('app.reason', :reason, true)"
)


def _params(session: Session) -> dict:
    return {
        "app": APP_NAME,
        "actor": session.info.get(_ACTOR) or "",
        "reason": session.info.get(_REASON) or "",
    }


@event.listens_for(Session, "after_begin")
def _set_audit_settings(session: Session, transaction, connection) -> None:
    connection.execute(_SET_CONFIG, _params(session))


def _apply_now(session: Session) -> None:
    """The transaction may already be open (the authentication reads the database first):
    set the values on it too. If none is open, this opens one, and the event sets them."""
    session.execute(_SET_CONFIG, _params(session))


def set_audit_actor(session: Session, user_id) -> None:
    """The connected user becomes the author of the writes of this Session."""
    session.info[_ACTOR] = str(user_id) if user_id else ""
    _apply_now(session)


def set_audit_reason(session: Session, reason: Optional[str]) -> None:
    """Reason of the writes that follow, in this Session (empty to remove it)."""
    session.info[_REASON] = (reason or "").strip()
    _apply_now(session)
