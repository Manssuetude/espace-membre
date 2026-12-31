"""Work groups of a session (EM-071).

The members of a commission that holds manage_session_plan (Activités) draw the groups of a
session among its registrants, then rework them by hand: move a person, take out someone who
did not come, add a registrant, name or remove a leader. A leader per group is optional.
The registrants of the session (guests included, while their access is open, EM-023) and
those commission members see the groups; other members do not.
"""
import random
import string
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.audit_context import set_audit_reason
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.user import User
from app.models.work_group import WorkGroup, WorkGroupMember
from app.services.commission_capabilities import has_commission_capability
from app.services.session_responses import group_member_out
from app.services.session_status import CANCELLED, session_status

CAPABILITY = "manage_session_plan"
COLORS = ["primary", "accent", "secondary", "success"]
MAX_GROUPS = len(string.ascii_uppercase)


class WorkGroupRefused(Exception):
    """A refused action, with the message shown to the member and the HTTP status."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class WorkGroupService:
    def __init__(self, db: Session):
        self.db = db

    # Rights

    def can_manage(self, user: User) -> bool:
        return user.role != "guest" and has_commission_capability(self.db, user, CAPABILITY)

    def _is_registered(self, session_id, user_id) -> bool:
        return self.db.query(SessionRegistration.id).filter(
            SessionRegistration.session_id == session_id,
            SessionRegistration.user_id == user_id,
        ).first() is not None

    def can_see(self, user: User, session: SessionModel) -> bool:
        if user.role == "guest":
            from app.services.session_service import SessionService

            open_ids = SessionService(self.db).guest_open_session_ids(str(user.id))
            return session.id in open_ids and self._is_registered(session.id, user.id)
        return self._is_registered(session.id, user.id) or self.can_manage(user)

    def _session(self, session_id: str) -> SessionModel:
        from uuid import UUID

        try:
            UUID(str(session_id))
        except ValueError:
            raise WorkGroupRefused("Séance introuvable", 404)
        session = self.db.query(SessionModel).filter(SessionModel.id == session_id).first()
        if session is None:
            raise WorkGroupRefused("Séance introuvable", 404)
        return session

    def _managed_session(self, session_id: str, user: User) -> SessionModel:
        session = self._session(session_id)
        if not self.can_manage(user):
            raise WorkGroupRefused("Réservé à la commission chargée du plan de séance", 403)
        return session

    # Reads

    def _groups(self, session_id) -> List[WorkGroup]:
        return self.db.query(WorkGroup).filter(
            WorkGroup.session_id == session_id
        ).order_by(WorkGroup.letter).all()

    @staticmethod
    def _group_out(group: WorkGroup) -> dict:
        members = sorted(group.members, key=lambda m: (not m.is_leader, m.user.last_name or "", m.user.first_name or ""))
        return {
            "id": str(group.id),
            "name": group.name,
            "letter": group.letter,
            "color": group.color,
            "members": [group_member_out(m.user, m.is_leader) for m in members],
        }

    def visible_groups(self, session_id: str, user: User) -> List[dict]:
        session = self._session(session_id)
        if not self.can_see(user, session):
            raise WorkGroupRefused("Réservé aux inscrits de la séance", 403)
        return [self._group_out(group) for group in self._groups(session.id)]

    def manage_view(self, session_id: str, user: User) -> dict:
        """Groups and every registrant with their group, for the screen of the commission."""
        session = self._managed_session(session_id, user)
        placed = {
            member.user_id: member
            for group in self._groups(session.id) for member in group.members
        }
        registrants = []
        for user_row in self._registrants(session.id):
            member = placed.get(user_row.id)
            out = group_member_out(user_row, bool(member and member.is_leader))
            out["groupId"] = str(member.work_group_id) if member else None
            registrants.append(out)
        return {
            "groups": [self._group_out(group) for group in self._groups(session.id)],
            "registrants": registrants,
            "isCancelled": session_status(session) == CANCELLED,
        }

    def _registrants(self, session_id) -> List[User]:
        return self.db.query(User).join(
            SessionRegistration, SessionRegistration.user_id == User.id
        ).filter(SessionRegistration.session_id == session_id).order_by(
            User.last_name, User.first_name, User.id
        ).all()

    # Writes

    def draw(self, session_id: str, user: User, number_of_groups: int, with_leaders: bool) -> List[dict]:
        """Draws the groups at random among the registrants; replaces the groups already made."""
        session = self._managed_session(session_id, user)
        if session_status(session) == CANCELLED:
            raise WorkGroupRefused("Séance annulée : pas de groupes", 409)
        user_ids = [row.id for row in self._registrants(session.id)]
        if len(user_ids) < number_of_groups:
            raise WorkGroupRefused(
                f"Pas assez d'inscrits ({len(user_ids)}) pour {number_of_groups} groupes", 400
            )
        set_audit_reason(self.db, "Tirage des groupes de travail")
        self._delete_groups(session.id)
        groups = [self._new_group(session.id, index) for index in range(number_of_groups)]
        self.db.flush()
        random.shuffle(user_ids)
        for index, user_id in enumerate(user_ids):
            group_index = index % number_of_groups
            self.db.add(WorkGroupMember(
                work_group_id=groups[group_index].id,
                user_id=user_id,
                is_leader=with_leaders and index < number_of_groups,
            ))
        self.db.commit()
        return [self._group_out(group) for group in self._groups(session.id)]

    def _new_group(self, session_id, index: int) -> WorkGroup:
        letter = string.ascii_uppercase[index]
        group = WorkGroup(
            session_id=session_id, name=f"Groupe {letter}", letter=letter, color=COLORS[index % len(COLORS)]
        )
        self.db.add(group)
        return group

    def _delete_groups(self, session_id) -> None:
        for group in self._groups(session_id):
            self.db.delete(group)
        self.db.flush()

    def clear(self, session_id: str, user: User) -> None:
        session = self._managed_session(session_id, user)
        set_audit_reason(self.db, "Suppression des groupes de travail")
        self._delete_groups(session.id)
        self.db.commit()

    def place(
        self, session_id: str, user: User, member_id: str,
        group_id: Optional[str], is_leader: Optional[bool], move: bool = True,
    ) -> List[dict]:
        """With move: puts a registrant in a group (group_id) or takes them out (group_id None).
        Without move: only changes whether they lead their current group (is_leader)."""
        session = self._managed_session(session_id, user)
        target = self._target_member(session, member_id)
        groups = {str(group.id): group for group in self._groups(session.id)}
        if group_id is not None and group_id not in groups:
            raise WorkGroupRefused("Groupe introuvable pour cette séance", 404)
        current = None
        if groups:
            current = self.db.query(WorkGroupMember).filter(
                WorkGroupMember.user_id == target.id,
                WorkGroupMember.work_group_id.in_([g.id for g in groups.values()]),
            ).first()
        set_audit_reason(self.db, "Remaniement des groupes de travail")
        if not move:
            if current is None:
                raise WorkGroupRefused("Cet inscrit n'est dans aucun groupe", 400)
            if is_leader is not None:
                current.is_leader = is_leader
        elif group_id is None:
            if current is not None:
                self.db.delete(current)
        else:
            self._move(current, target, groups[group_id], is_leader)
        self.db.commit()
        return [self._group_out(group) for group in self._groups(session.id)]

    def _target_member(self, session: SessionModel, member_id: str) -> User:
        from uuid import UUID

        try:
            UUID(str(member_id))
        except ValueError:
            raise WorkGroupRefused("Inscrit introuvable", 404)
        if not self._is_registered(session.id, member_id):
            raise WorkGroupRefused("Seul un inscrit à la séance peut être placé dans un groupe", 400)
        return self.db.query(User).filter(User.id == member_id).first()

    def _move(self, current: Optional[WorkGroupMember], target: User, group: WorkGroup, is_leader) -> None:
        if current is None:
            self.db.add(WorkGroupMember(work_group_id=group.id, user_id=target.id, is_leader=bool(is_leader)))
            return
        if current.work_group_id != group.id:
            current.work_group_id = group.id
            current.is_leader = bool(is_leader)
        elif is_leader is not None:
            current.is_leader = is_leader
