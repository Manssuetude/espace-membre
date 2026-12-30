"""What a member may see of another member (EM-009), built on the server only.

public_profiles() is the only way to turn users into MemberPublicProfile. Rules
(workshop of 23/12/2026, review of 28/12/2026):
- always visible: name, photo, commissions, bio, date of arrival;
- shown only if the owner set the key to true in users.directory_visibility (all
  false by default): phone, personal e-mail, city, birth date, job, links, CV;
- never returned to other members: login e-mail, address, postal code, emergency
  contact. They are not even read here.
Guests and suspended members are left out of the lists by their callers
(listable_members_filter()).
"""
from collections import defaultdict
from typing import Dict, Iterable, List

from sqlalchemy.orm import Session

from app.models.commission import Commission, CommissionMember
from app.models.user import User
from app.schemas.user import DIRECTORY_VISIBILITY_KEYS, MemberCommission, MemberPublicProfile

LISTABLE_ROLES = ("member", "admin", "super_admin")


def listable_members_filter():
    """Who appears in a member list: active members (v1 admins included). Never
    guests, never suspended members."""
    return (User.status == "active", User.role.in_(LISTABLE_ROLES))


def is_visible(user: User, key: str) -> bool:
    visibility = user.directory_visibility or {}
    return key in DIRECTORY_VISIBILITY_KEYS and visibility.get(key) is True


def _current_commissions(db: Session, user_ids: List) -> Dict[str, List[MemberCommission]]:
    if not user_ids:
        return {}
    rows = (
        db.query(CommissionMember.user_id, Commission.id, Commission.name)
        .join(Commission, Commission.id == CommissionMember.commission_id)
        .filter(CommissionMember.user_id.in_(user_ids), CommissionMember.left_at.is_(None))
        .order_by(Commission.name)
        .all()
    )
    result: Dict[str, List[MemberCommission]] = defaultdict(list)
    for user_id, commission_id, name in rows:
        result[str(user_id)].append(MemberCommission(id=str(commission_id), name=name))
    return result


def public_profiles(db: Session, users: Iterable[User]) -> List[MemberPublicProfile]:
    users = list(users)
    commissions = _current_commissions(db, [user.id for user in users])
    return [_public_profile(user, commissions.get(str(user.id), [])) for user in users]


def _public_profile(user: User, commissions: List[MemberCommission]) -> MemberPublicProfile:
    def shown(key, value):
        return value if is_visible(user, key) else None

    return MemberPublicProfile(
        id=str(user.id),
        firstName=user.first_name,
        lastName=user.last_name,
        name=f"{user.first_name} {user.last_name}".strip(),
        avatar=user.avatar_url,
        bio=user.bio,
        memberSince=user.member_since.isoformat() if user.member_since else None,
        role=user.role,
        commissions=commissions,
        phone=shown("phone", user.phone),
        personalEmail=shown("personal_email", user.personal_email),
        city=shown("city", user.city),
        birthDate=shown("birth_date", user.birth_date.isoformat() if user.birth_date else None),
        jobTitle=shown("job_title", user.job_title),
        links=shown("links", user.links),
        cvUrl=shown("cv_url", user.cv_url),
    )
