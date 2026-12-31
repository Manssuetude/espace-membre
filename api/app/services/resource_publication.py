"""Who publishes the resources of the sessions (EM-021).

No proposal and no validation any more: the members of a commission that holds the
capability publish, update and remove, and a resource is always attached to a session.
- kind session_resource: capability publish_session_resources;
- kind minutes (comptes rendus): capability publish_minutes.
"""
from sqlalchemy.orm import Session

from app.models.user import User
from app.services.commission_capabilities import has_commission_capability

KIND_CAPABILITY = {
    "session_resource": "publish_session_resources",
    "minutes": "publish_minutes",
}
KINDS = tuple(KIND_CAPABILITY)
DEFAULT_KIND = "session_resource"
# The old validation circuit is gone (docs/schema-workspace: resources.status "ne sert
# plus"): a published resource is stored as approved, so the v1 readers keep showing it.
PUBLISHED_STATUS = "approved"


def can_publish(db: Session, user: User, kind: str) -> bool:
    capability = KIND_CAPABILITY.get(kind)
    return capability is not None and has_commission_capability(db, user, capability)


def publication_rights(db: Session, user: User) -> dict:
    """What the member may publish, for the buttons of the web app."""
    return {
        "canPublishResources": can_publish(db, user, "session_resource"),
        "canPublishMinutes": can_publish(db, user, "minutes"),
    }
