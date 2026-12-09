"""Access granted by commission membership.

Roles (member, admin, super_admin) say what someone is in the tool; some screens are shared
with the people of a commission instead, e.g. members management is read by the Secretariat,
the Bureau and the Integration commission. A commission is matched on its name, ignoring case
and accents, so "Secrétariat", "SECRETARIAT" and "Secrétariat général" all count.
"""
import unicodedata
from typing import Callable, Iterable, List

from fastapi import Depends
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenException
from app.database import get_db
from app.dependencies import get_current_user
from app.models.commission import Commission, CommissionMember
from app.models.user import User

SECRETARIAT = "secretariat"
BUREAU = "bureau"
INTEGRATION = "integration"
COMMUNICATION_DIGITALE = "communication digitale"

ADMIN_ROLES = ("admin", "super_admin")


def normalize(text: str) -> str:
    """Lowercase without accents: 'Intégration' -> 'integration'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def active_commission_names(db: Session, user) -> List[str]:
    """Names of the active commissions the user belongs to or leads."""
    rows = (
        db.query(Commission.name)
        .outerjoin(CommissionMember, CommissionMember.commission_id == Commission.id)
        .filter(
            Commission.status == "active",
            or_(Commission.leader_id == user.id, CommissionMember.user_id == user.id),
        )
        .distinct()
        .all()
    )
    return [name for (name,) in rows]


def in_commission(db: Session, user, prefixes: Iterable[str]) -> bool:
    wanted = tuple(prefixes)
    return any(normalize(name).startswith(wanted) for name in active_commission_names(db, user))


def admin_or_commission(*prefixes: str) -> Callable:
    """FastAPI dependency: admins, plus the members and leaders of the given commissions."""

    def dependency(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
        if current_user.role in ADMIN_ROLES or in_commission(db, current_user, prefixes):
            return current_user
        raise ForbiddenException("Accès réservé aux administrateurs et aux commissions concernées")

    return dependency


def commission_people(db: Session, prefixes: Iterable[str], leaders_only: bool = False) -> List[User]:
    """Active accounts that lead, and unless leaders_only belong to, the active commissions whose name
    starts with one of the prefixes. Each person once."""
    wanted = tuple(prefixes)
    commissions = [
        c for c in db.query(Commission).filter(Commission.status == "active") if normalize(c.name).startswith(wanted)
    ]
    if not commissions:
        return []
    ids = {c.leader_id for c in commissions if c.leader_id}
    if not leaders_only:
        ids |= {
            user_id
            for (user_id,) in db.query(CommissionMember.user_id).filter(
                CommissionMember.commission_id.in_([c.id for c in commissions])
            )
        }
    if not ids:
        return []
    return db.query(User).filter(User.id.in_(ids), User.status == "active").all()


def leads_an_active_commission(db: Session, user) -> bool:
    return db.query(Commission.id).filter(Commission.status == "active", Commission.leader_id == user.id).first() is not None


def admin_or_commission_leader(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    """FastAPI dependency: admins and the leaders of an active commission."""
    if current_user.role in ADMIN_ROLES or leads_an_active_commission(db, current_user):
        return current_user
    raise ForbiddenException("Accès réservé aux chefs de commission et aux administrateurs")
