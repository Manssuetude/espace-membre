"""Reason of the refusal of an invitation request, given by the Espace Bureau (EB-112, EM-074).

The EB stores it in bureau.invitation_request_refusals and exposes it to em_api through the
read-only view bureau.v_refus_invitations (request_id, reason, refused_at), never the table nor
who refused. The view lists only the requests whose public.invitation_requests.status is
'rejected'. The EM shows a member only the reasons of their own requests: the caller passes
those ids.

A request refused before EB-112 has no row in the view: no reason is shown. Same when the view
is not there (local or test database without the EB schemas).
"""
import logging

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

QUERY = text(
    "SELECT request_id, reason FROM bureau.v_refus_invitations WHERE request_id IN :ids"
).bindparams(bindparam("ids", expanding=True, type_=UUID(as_uuid=True)))


def refusal_reasons(db: Session, request_ids) -> dict[str, str]:
    """{request id: reason} for these refused requests. The query runs in a savepoint: if the
    view is missing, the caller's transaction goes on and no reason is shown."""
    try:
        with db.begin_nested():
            rows = db.execute(QUERY, {"ids": list(request_ids)}).all()
    except DBAPIError:
        logger.warning("bureau.v_refus_invitations unreadable, no refusal reason shown")
        return {}
    return {str(request_id): reason for request_id, reason in rows if reason and str(reason).strip()}
