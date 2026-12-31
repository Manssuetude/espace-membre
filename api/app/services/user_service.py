from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import Optional, Dict
from datetime import datetime, timezone
import logging

from app.models.user import User
from app.schemas.user import DIRECTORY_VISIBILITY_KEYS, DirectoryVisibilityUpdate, MyProfileUpdate, UserResponse
from app.core.audit_context import set_audit_reason
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.member_directory import listable_members_filter, public_profiles
from app.services.user_responses import full_user_response

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, db: Session):
        self.db = db
    
    def _invalidate_cache(self):
        """Invalidate all user-related caches"""
        list_cache.invalidate_pattern("users_list")
        dashboard_cache.invalidate_pattern("member_dashboard")
        dashboard_cache.invalidate_pattern("admin_dashboard")
    
    def get_users(self, search: Optional[str] = None, page: int = 1, limit: int = 10) -> Dict:
        """The directory the members read: public profiles of active members, paginated,
        with the count of active members (EM-009, EM-014). No cache: a member suspended in
        the Espace Bureau leaves it at the next read."""
        query = self.db.query(User).filter(*listable_members_filter())
        if search:
            # By name only: a member must not probe the e-mail of another one.
            search_term = f"%{search.lower()}%"
            query = query.filter(or_(User.first_name.ilike(search_term), User.last_name.ilike(search_term)))
        total = query.count()
        # Fixed order, so that pages never overlap: last name, first name, then id.
        users = query.order_by(User.last_name, User.first_name, User.id).offset((page - 1) * limit).limit(limit).all()
        result = PaginatedResponse(
            data=public_profiles(self.db, users),
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit,
        )
        return {**result.model_dump(), "stats": self._member_stats()}

    def _member_stats(self) -> Dict:
        """For members and guests: only the count of active members (admins included)."""
        return {"activeMembers": self.db.query(User).filter(*listable_members_filter()).count()}

    def get_user_by_id(self, user_id: str, include_history: bool = True, user: Optional[User] = None) -> Optional[UserResponse]:
        """
        Get user by ID with optional history data.
        
        Args:
            user_id: User ID
            include_history: If True, includes poll history, feedbacks history, and session attendance history
            user: Optional pre-loaded User object to avoid duplicate query
        
        Returns:
            UserResponse with user data and optionally history
        """
        if user is None:
            user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        return full_user_response(self.db, user, include_history=include_history)
    
    # Column of public.users for each field of MyProfileUpdate.
    OWN_PROFILE_COLUMNS = {
        "firstName": "first_name",
        "lastName": "last_name",
        "phone": "phone",
        "address": "address",
        "postalCode": "postal_code",
        "city": "city",
        "bio": "bio",
        "avatar": "avatar_url",
    }

    def update_own_profile(self, user: User, data: MyProfileUpdate) -> UserResponse:
        """A member changes their own profile (EM-013).

        Only the keys sent are written; an emptied field becomes NULL. Role, status, mail
        and the v2 fields written by other screens are never touched here. The journal of
        the EB gets the member as author (set by the authentication) and this reason.
        """
        set_audit_reason(self.db, "Modification du profil par le membre")
        for field in data.model_fields_set:
            column = self.OWN_PROFILE_COLUMNS.get(field)
            if column:
                setattr(user, column, getattr(data, field))
        user.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        return self.get_user_by_id(str(user.id), include_history=False, user=user)

    def update_directory_visibility(self, user: User, data: DirectoryVisibilityUpdate) -> Dict[str, bool]:
        """A member chooses what the directory shows of them (EM-014).

        The stored value always holds the seven keys, hidden by default.
        """
        set_audit_reason(self.db, "Visibilité dans l'annuaire modifiée par le membre")
        current = {key: (user.directory_visibility or {}).get(key) is True for key in DIRECTORY_VISIBILITY_KEYS}
        for key in data.model_fields_set:
            value = getattr(data, key)
            if value is not None:
                current[key] = value
        user.directory_visibility = current
        user.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        return current
