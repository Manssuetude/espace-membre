"""The member directory: one card per active member, built from what each member chose to show.

Guests, suspended and left accounts are not in it. Visibility rules live in app.core.profile; the
emergency contact is outside them and only reaches the person, the Bureau and the admins."""
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.permissions import ADMIN_ROLES, BUREAU, in_commission, normalize
from app.core.profile import effective_visibility
from app.models.user import User
from app.models.user_award import UserAwardWin
from app.services.member_management_service import MemberManagementService

# LinkedIn first, then the personal site, then the rest
_LINK_ORDER = {"linkedin": 0, "website": 1}


class DirectoryService:
    def __init__(self, db: Session):
        self.db = db

    def _population(self):
        return self.db.query(User).filter(User.status == "active", User.role != "guest")

    def list_cards(self, viewer: User, search: Optional[str], page: int, limit: int) -> dict:
        query = self._population()
        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            query = query.filter(
                func.lower(User.first_name).like(term)
                | func.lower(User.last_name).like(term)
                | func.lower(User.first_name + " " + User.last_name).like(term)
                | func.lower(func.coalesce(User.job_title, "")).like(term)
            )
        total = query.count()
        users = (
            query.order_by(func.lower(User.last_name), func.lower(User.first_name), User.id)
            .offset((page - 1) * limit)
            .limit(limit)
            .all()
        )
        return {
            "data": self._cards(viewer, users),
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": (total + limit - 1) // limit,
        }

    def search_skills(self, viewer: User, search: Optional[str], page: int, limit: int) -> dict:
        """Members who listed skills, matching the search (case and accents ignored), for commission
        leaders and admins. A member who set their skills to private is not found."""
        term = normalize(search or "")
        is_admin = viewer.role in ADMIN_ROLES
        is_bureau = is_admin or in_commission(self.db, viewer, (BUREAU,))

        found = []
        candidates = self._population().filter(User.skills.isnot(None)).all()
        for user in sorted(candidates, key=lambda u: (u.last_name.lower(), u.first_name.lower(), str(u.id))):
            skills = user.skills or []
            audience = effective_visibility(user)["skills"]
            if not skills or not (is_admin or audience == "members" or (audience == "bureau" and is_bureau)):
                continue
            matched = [s for s in skills if term in normalize(s)] if term else []
            if term and not matched:
                continue
            found.append((user, skills, matched))

        total = len(found)
        window = found[(page - 1) * limit: page * limit]
        commissions = MemberManagementService(self.db).commissions_by_user([u.id for u, _, _ in window])
        return {
            "data": [
                {
                    "id": str(user.id),
                    "firstName": user.first_name,
                    "lastName": user.last_name,
                    "name": f"{user.first_name} {user.last_name}".strip(),
                    "avatar": user.avatar_url,
                    "skills": skills,
                    "matched": matched,
                    "commissions": commissions.get(str(user.id), []),
                }
                for user, skills, matched in window
            ],
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": (total + limit - 1) // limit,
        }

    def get_card(self, viewer: User, user_id: str) -> Optional[dict]:
        user = self._population().filter(User.id == user_id).first()
        if user is None:
            return None
        return self._cards(viewer, [user])[0]

    # ------------------------------------------------------------------------------------------------

    def _cards(self, viewer: User, users: List[User]) -> List[dict]:
        ids = [u.id for u in users]
        commissions = MemberManagementService(self.db).commissions_by_user(ids)
        awards = self._awards(ids)
        is_admin = viewer.role in ADMIN_ROLES
        is_bureau = is_admin or in_commission(self.db, viewer, (BUREAU,))
        return [
            self._card(user, viewer, is_admin, is_bureau, commissions.get(str(user.id), []), awards.get(user.id, []))
            for user in users
        ]

    def _awards(self, user_ids: List) -> Dict:
        if not user_ids:
            return {}
        rows = (
            self.db.query(UserAwardWin)
            .filter(UserAwardWin.user_id.in_(user_ids))
            .order_by(UserAwardWin.year.desc(), UserAwardWin.awarded_at.desc())
            .all()
        )
        by_user: Dict = {}
        for win in rows:
            by_user.setdefault(win.user_id, []).append({"name": win.award_name, "icon": win.award_icon, "year": win.year})
        return by_user

    @staticmethod
    def _card(user: User, viewer: User, is_admin: bool, is_bureau: bool, commissions: List[dict], awards: List[dict]) -> dict:
        is_owner = user.id == viewer.id
        choices = effective_visibility(user)

        def shown(field: str) -> bool:
            if is_owner or is_admin:
                return True
            audience = choices[field]
            return audience == "members" or (audience == "bureau" and is_bureau)

        card = {
            "id": str(user.id),
            "firstName": user.first_name,
            "lastName": user.last_name,
            "name": f"{user.first_name} {user.last_name}".strip(),
            "avatar": user.avatar_url,
            "role": user.role,
            "memberSince": user.member_since.isoformat() if user.member_since else None,
            "commissions": commissions,
            "awards": awards,
        }
        if shown("email"):
            card["email"] = user.email
        if shown("phone") and user.phone:
            card["phone"] = user.phone
        if shown("dateOfBirth") and user.date_of_birth:
            card["birthday"] = user.date_of_birth.strftime("%m-%d")  # day and month: the year is never shown
        if shown("jobTitle") and user.job_title:
            card["jobTitle"] = user.job_title
        if shown("skills") and user.skills:
            card["skills"] = user.skills
        if shown("socialLinks") and user.social_links:
            card["socialLinks"] = sorted(user.social_links, key=lambda link: _LINK_ORDER.get(link.get("type"), 99))
        if (is_owner or is_bureau) and (user.emergency_contact_name or user.emergency_contact_phone):
            card["emergencyContact"] = {"name": user.emergency_contact_name, "phone": user.emergency_contact_phone}
        return card
