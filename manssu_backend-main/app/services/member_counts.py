"""The one definition of the association's people counters.

A member is any account that is not a guest and not deleted. Everything that shows a count of members
(dashboards, the admin users page, the members management page) must come from here, so the numbers
always agree."""
from typing import Dict

from sqlalchemy.orm import Query, Session

from app.models.user import User


class MemberCounts:
    def __init__(self, db: Session):
        self.db = db

    def _members(self) -> Query:
        """Members and admins, in any status except deleted. Guests are not members."""
        return self.db.query(User).filter(User.role != "guest", User.status != "deleted")

    def active(self) -> int:
        """Members and admins whose account is active: the people in the association now."""
        return self._members().filter(User.status == "active").count()

    def suspended(self) -> int:
        return self._members().filter(User.status == "suspended").count()

    def left(self) -> int:
        return self._members().filter(User.status == "left").count()

    def total(self) -> int:
        return self._members().count()

    def administrators(self) -> int:
        """Active admins and super admins."""
        return self._members().filter(User.status == "active", User.role.in_(["admin", "super_admin"])).count()

    def guests(self) -> int:
        return self.db.query(User).filter(User.role == "guest").count()

    def all(self) -> Dict[str, int]:
        return {
            "active": self.active(),
            "suspended": self.suspended(),
            "left": self.left(),
            "total": self.total(),
            "administrators": self.administrators(),
            "guests": self.guests(),
        }
