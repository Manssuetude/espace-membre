from sqlalchemy.orm import Session
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from typing import Optional, Dict
from datetime import datetime, timezone
import logging

from app.models.user import User
from app.schemas.user import DIRECTORY_VISIBILITY_KEYS, DirectoryVisibilityUpdate, MyProfileUpdate, UserCreate, UserUpdate, UserResponse
from app.core.audit_context import set_audit_reason
from app.core.exceptions import ConflictException
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.email_service import ResendEmailService, EmailService
from app.services.member_directory import listable_members_filter, public_profiles
from app.services.user_responses import full_user_response, sessions_counts, user_response

logger = logging.getLogger(__name__)


EMAIL_TAKEN = "Un utilisateur existe déjà avec cette adresse e-mail."

class UserService:
    def __init__(self, db: Session):
        self.db = db
    
    def _invalidate_cache(self):
        """Invalidate all user-related caches"""
        list_cache.invalidate_pattern("users_list")
        dashboard_cache.invalidate_pattern("member_dashboard")
        dashboard_cache.invalidate_pattern("admin_dashboard")
    
    def _send_guest_promoted_email(self, user: User):
        """
        Send a welcome/congratulations email when a guest becomes a member.
        Uses a dedicated template when available, otherwise falls back to welcome email.
        """
        try:
            email_service = EmailService()
            to_name = f"{user.first_name} {user.last_name}"

            if hasattr(email_service, "send_guest_promoted_to_member_email"):
                email_service.send_guest_promoted_to_member_email(
                    to_email=user.email,
                    to_name=to_name
                )
            else:
                email_service.send_welcome_email(
                    to_email=user.email,
                    to_name=to_name,
                    temporary_password=None
                )
        except Exception as e:
            # Log error but don't fail the role change if email fails
            logger.error(
                f"Failed to send guest->member email to {user.email}: {str(e)}"
            )
    
    def get_users(
        self,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        limit: int = 10,
        member_only: bool = False
    ) -> Dict:
        """Users, paginated, with overall stats. member_only: the directory the members read
        (public profiles of active members); otherwise the v1 admin list (status filter)."""
        # No cache for the list the members read (EM-014): a member suspended in the Espace
        # Bureau must leave it at the next read. The v1 admin list keeps its cache.
        use_cache = not member_only
        cache_key = f"users_list_status:{status or 'all'}_search:{search or ''}_page:{page}_limit:{limit}_member_only:{member_only}"
        if use_cache:
            cached_data = list_cache.get(cache_key)
            if cached_data is not None:
                return cached_data
        
        query = self._users_query(status, search, member_only)
        total = query.count()
        # Fixed order, so that pages never overlap: last name, first name, then id.
        users = query.order_by(User.last_name, User.first_name, User.id).offset((page - 1) * limit).limit(limit).all()
        stats = self._member_stats() if member_only else self._admin_stats()

        # Members read other members: public profile only (EM-009). The full schema
        # below is for the v1 admin, until EM-026.
        if member_only:
            result = PaginatedResponse(
                data=public_profiles(self.db, users),
                total=total,
                page=page,
                limit=limit,
                totalPages=(total + limit - 1) // limit
            )
            response = {**result.model_dump(), "stats": stats}
            if use_cache:
                list_cache.set(cache_key, response)
            return response

        counts = sessions_counts(self.db, [u.id for u in users])
        # No history and no v2 profile in the list of the v1 admin.
        user_responses = [user_response(u, counts.get(str(u.id), 0)) for u in users]

        result = PaginatedResponse(
            data=user_responses, total=total, page=page, limit=limit, totalPages=(total + limit - 1) // limit
        )
        response = {**result.model_dump(), "stats": stats}
        if use_cache:
            list_cache.set(cache_key, response)
        return response
    
    def _users_query(self, status: Optional[str], search: Optional[str], member_only: bool):
        """Members see the active members only, admins included: no guest, no suspended member
        (EM-009). The v1 admin filters by status. Search by name for members, by name or login
        e-mail for the v1 admin only (a member must not probe the e-mail of another one)."""
        query = self.db.query(User)
        if member_only:
            query = query.filter(*listable_members_filter())
        elif status and status != "all":
            query = query.filter(User.status == status)
        if search:
            search_term = f"%{search.lower()}%"
            searched = [User.first_name.ilike(search_term), User.last_name.ilike(search_term)]
            if not member_only:
                searched.append(User.email.ilike(search_term))
            query = query.filter(or_(*searched))
        return query

    def _member_stats(self) -> Dict:
        """For members and guests: only the count of active members (admins included)."""
        return {"activeMembers": self.db.query(User).filter(*listable_members_filter()).count()}

    def _admin_stats(self) -> Dict:
        """For the v1 admin. Suspended members and admins; guests are counted apart."""
        users = self.db.query(User)
        return {
            "totalMembers": users.filter(User.role == "member").count(),
            "activeMembers": users.filter(User.role == "member", User.status == "active").count(),
            "administrators": users.filter(User.role.in_(["admin", "super_admin"])).count(),
            "inactive": users.filter(User.status == "suspended", User.role != "guest").count(),
            "guests": users.filter(User.role == "guest").count(),
        }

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
    
    def create_user(self, data: UserCreate) -> UserResponse:
        """Create a new user. An e-mail already taken is a 409, not a 500."""
        if self.db.query(User.id).filter(User.email == data.email).first():
            raise ConflictException(EMAIL_TAKEN)
        user = User(
            email=data.email,
            first_name=data.firstName,
            last_name=data.lastName,
            phone=data.phone,
            address=data.address,
            avatar_url=data.avatar,
            role=data.role,
            status="active",
            member_since=datetime.now(timezone.utc)
        )
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError:  # the same e-mail created at the same moment
            self.db.rollback()
            raise ConflictException(EMAIL_TAKEN)
        self.db.refresh(user)
        self._invalidate_cache()
        
        # Send welcome email
        email_service = ResendEmailService()
        email_service.send_welcome_email(
            to_email=user.email,
            to_name=f"{user.first_name} {user.last_name}",
            temporary_password=None  # No password needed - authentication via OTP
        )
        
        return full_user_response(self.db, user)
    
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

    def update_user(self, user_id: str, data: UserUpdate, current_user_role: Optional[str] = None) -> Optional[UserResponse]:
        """
        Update user.
        
        Args:
            user_id: ID of user to update
            data: UserUpdate data
            current_user_role: Role of the current user performing the action (for permission checks)
        
        Returns:
            UserResponse if successful, None if user not found
        
        Raises:
            ValueError: If trying to update an admin's role without super_admin role

        The status is never written here: the Espace Bureau suspends and reactivates (EB-022).
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        # Check permissions for role changes on admins
        if current_user_role and user.role in ["admin", "super_admin"]:
            if data.role is not None and current_user_role != "super_admin":
                raise ValueError("Seuls les super administrateurs peuvent modifier le rôle d'autres administrateurs")
        
        # Track if email is being changed
        old_email = user.email
        old_role = user.role
        email_changed = False
        
        if data.firstName is not None:
            user.first_name = data.firstName
        if data.lastName is not None:
            user.last_name = data.lastName
        if data.email is not None:
            if data.email != old_email:
                email_changed = True
            user.email = data.email
        if data.phone is not None:
            user.phone = data.phone
        if data.address is not None:
            user.address = data.address
        if data.postalCode is not None:
            user.postal_code = data.postalCode
        if data.city is not None:
            user.city = data.city
        if data.bio is not None:
            user.bio = data.bio
        if data.avatar is not None:
            user.avatar_url = data.avatar
        if data.role is not None:
            user.role = data.role
        
        user.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        
        # Send email notification if email was changed
        if email_changed:
            email_service = ResendEmailService()
            email_service.send_email_changed_notification(
                to_email=user.email,
                to_name=f"{user.first_name} {user.last_name}",
                old_email=old_email,
                new_email=user.email
            )

        # Send welcome/congratulations email when a guest is promoted to member
        if old_role == "guest" and user.role == "member":
            self._send_guest_promoted_email(user)
        
        return full_user_response(self.db, user)
    
    def upgrade_guest_to_member(self, user_id: str) -> Optional[UserResponse]:
        """
        Upgrade a guest user to member.
        
        Args:
            user_id: ID of guest user to upgrade
            
        Returns:
            UserResponse if successful, None if user not found or not a guest
            
        Raises:
            ValueError: If user is not a guest
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        if user.role != "guest":
            raise ValueError("Seuls les invités peuvent être promus membres")
        
        user.role = "member"
        user.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        self._send_guest_promoted_email(user)
        return full_user_response(self.db, user)
