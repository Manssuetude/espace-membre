from sqlalchemy.orm import Session
from sqlalchemy import or_, func, and_
from typing import Optional, List, Dict
from datetime import datetime, timezone
import logging

from app.models.user import User
from app.services.audit_service import AuditAction, AuditService
from app.models.guest_decision import GuestDecision
from app.core.profile import effective_visibility, missing_required_fields
from app.models.session import SessionRegistration, Session
from app.models.feedback import Feedback
from app.models.theme import Theme
from app.models.poll import Poll, PollVote, PollOption
from app.schemas.user import UserCreate, UserUpdate, UserResponse
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache, dashboard_cache
from app.services.email_service import ResendEmailService, EmailService

logger = logging.getLogger(__name__)


class UserService:
    class StatusConflict(ValueError):
        """The account is already in the requested state (or cannot be put in it)."""

    def __init__(self, db: Session):
        self.db = db

    def _invalidate_cache(self):
        """Invalidate all user-related caches"""
        list_cache.invalidate_pattern("users_list")
        dashboard_cache.invalidate_pattern("member_dashboard")
        dashboard_cache.invalidate_pattern("admin_dashboard")
    
    def _invalidate_user_cache(self, user_id: Optional[str] = None):
        """Invalidate user-specific caches"""
        if user_id:
            dashboard_cache.delete(f"member_dashboard_{user_id}")

    def _send_guest_promoted_email(self, user: User, actor: Optional[User] = None):
        """Welcome mail 1 to the new member, and a notice to the people who must confirm them. A mail
        failure is logged and never undoes the promotion."""
        # Imported here: the welcome flow depends on permissions, which depend on this app's auth layer
        from app.services.welcome_service import WelcomeMailService

        try:
            welcome = WelcomeMailService(self.db)
            welcome.send_welcome_member(user)
            welcome.notify_responsables_of_validation(user, actor)
        except Exception as e:
            logger.error(f"Failed to send validation mails for {user.email}: {str(e)}", exc_info=True)

    def get_users(
        self,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        limit: int = 10,
        member_only: bool = False
    ) -> Dict:
        """
        Get all users with filtering and pagination, including stats.
        
        Args:
            status: Filter by status (all, active, suspended)
            search: Search in name/email
            page: Page number
            limit: Items per page
            member_only: If True, only show active members (for member access)
        
        Returns:
            Dict with paginated users and overall stats
        """
        # Check cache (include member_only in cache key)
        cache_key = f"users_list_status:{status or 'all'}_search:{search or ''}_page:{page}_limit:{limit}_member_only:{member_only}"
        cached_data = list_cache.get(cache_key)
        if cached_data is not None:
            return cached_data
        
        query = self.db.query(User).filter(User.status != "deleted")  # anonymized accounts are not listed
        
        # If member_only, restrict to active members (including admins) for non-admin viewers
        if member_only:
            query = query.filter(
                User.status == "active",
                User.role.in_(["member", "admin", "super_admin"])
            )
        else:
            # Filter by status (for admins)
            if status and status != "all":
                query = query.filter(User.status == status)
        
        # Search
        if search:
            search_term = f"%{search.lower()}%"
            query = query.filter(
                or_(
                    User.email.ilike(search_term),
                    User.first_name.ilike(search_term),
                    User.last_name.ilike(search_term)
                )
            )
        
        # Count total
        total = query.count()
        
        # Pagination
        offset = (page - 1) * limit
        users = query.offset(offset).limit(limit).all()
        
        # Calculate overall stats
        if member_only:
            # For members/guests, only show count of active members (including admins)
            active_members = self.db.query(User).filter(
                User.status == "active",
                User.role.in_(["member", "admin", "super_admin"])
            ).count()
            stats = {
                "activeMembers": active_members
            }
        else:
            # For admins, show all stats
            total_members = self.db.query(User).filter(User.role == "member").count()
            active_members = self.db.query(User).filter(
                User.role == "member",
                User.status == "active"
            ).count()
            administrators = self.db.query(User).filter(
                User.role.in_(["admin", "super_admin"])
            ).count()
            # Suspended members/admins (guests are counted separately)
            inactive = self.db.query(User).filter(
                User.status == "suspended",
                User.role != "guest"
            ).count()
            guests = self.db.query(User).filter(User.role == "guest").count()

            stats = {
                "totalMembers": total_members,
                "activeMembers": active_members,
                "administrators": administrators,
                "inactive": inactive,
                "guests": guests
            }
        
        # Batch calculate sessions count for all users to avoid N+1 queries
        user_ids = [u.id for u in users]
        
        # Batch count completed sessions per user (only sessions they actually attended)
        sessions_counts = {}
        if user_ids:
            sessions_data = self.db.query(
                SessionRegistration.user_id,
                func.count(SessionRegistration.id).label('count')
            ).join(
                Session,
                SessionRegistration.session_id == Session.id
            ).filter(
                and_(
                    SessionRegistration.user_id.in_(user_ids),
                    Session.status == "completed",
                    SessionRegistration.attended == True
                )
            ).group_by(SessionRegistration.user_id).all()
            
            sessions_counts = {str(user_id): count for user_id, count in sessions_data}
        
        # Build response with pre-calculated stats (no history for list view)
        user_responses = []
        for user in users:
            user_id_str = str(user.id)
            name = f"{user.first_name} {user.last_name}".strip()
            
            user_responses.append(UserResponse(
                id=user_id_str,
                email=user.email,
                firstName=user.first_name,
                lastName=user.last_name,
                name=name,
                # Contact details are only for admins: the directory shows the rest to every member
                phone=None if member_only else user.phone,
                address=None if member_only else user.address,
                postalCode=None if member_only else user.postal_code,
                city=None if member_only else user.city,
                bio=user.bio,
                avatar=user.avatar_url,
                role=user.role,
                status=user.status,
                sessionsCount=sessions_counts.get(user_id_str, 0),
                feedbacksCount=0,  # Not needed for list view
                themesCount=0,  # Not needed for list view
                memberSince=user.member_since.isoformat() if user.member_since else None,
                createdAt=user.created_at.isoformat() if user.created_at else None,
                updatedAt=user.updated_at.isoformat() if user.updated_at else None,
                lastLogin=user.last_login.isoformat() if user.last_login else None,
                pollHistory=None,
                feedbacksHistory=None,
                sessionAttendanceHistory=None
            ))
        
        result = PaginatedResponse(
            data=user_responses,
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit
        )
        
        response = {
            **result.model_dump(),
            "stats": stats
        }
        
        # Cache the result
        list_cache.set(cache_key, response)
        return response
    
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
        return self._user_to_dict(user, include_history=include_history)
    
    def create_user(self, data: UserCreate, actor: Optional[User] = None) -> UserResponse:
        """Create a new user"""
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
        self.db.flush()  # assigns the id used by the audit entry
        AuditService(self.db).record(
            actor,
            AuditAction.USER_CREATED,
            "user",
            str(user.id),
            target_label=user.email,
            after={"role": user.role, "status": user.status},
        )
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        
        # Send welcome email
        email_service = ResendEmailService()
        email_service.send_welcome_email(
            to_email=user.email,
            to_name=f"{user.first_name} {user.last_name}",
            temporary_password=None  # No password needed - authentication via OTP
        )
        
        return self._user_to_dict(user)
    
    def update_user(
        self,
        user_id: str,
        data: UserUpdate,
        current_user_role: Optional[str] = None,
        actor: Optional[User] = None
    ) -> Optional[UserResponse]:
        """
        Update user.
        
        Args:
            user_id: ID of user to update
            data: UserUpdate data
            current_user_role: Role of the current user performing the action (for permission checks)
        
        Returns:
            UserResponse if successful, None if user not found
        
        Raises:
            ValueError: If trying to update admin role/status without super_admin role
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        # Check permissions for role/status changes on admins
        if current_user_role and user.role in ["admin", "super_admin"]:
            if data.role is not None and current_user_role != "super_admin":
                raise ValueError("Seuls les super administrateurs peuvent modifier le rôle d'autres administrateurs")
            if data.status is not None and current_user_role != "super_admin":
                raise ValueError("Seuls les super administrateurs peuvent modifier le statut d'autres administrateurs")
        
        snapshot = self._audited_snapshot(user)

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
        if data.dateOfBirth is not None:
            user.date_of_birth = data.dateOfBirth
        if data.emergencyContactName is not None:
            user.emergency_contact_name = data.emergencyContactName.strip() or None
        if data.emergencyContactPhone is not None:
            user.emergency_contact_phone = data.emergencyContactPhone.strip() or None
        if data.jobTitle is not None:
            user.job_title = data.jobTitle.strip() or None
        if data.socialLinks is not None:
            user.social_links = [link.model_dump() for link in data.socialLinks]
        if data.skills is not None:
            user.skills = data.skills
        if data.fieldVisibility is not None:
            # Merged over what the member already chose, so changing one field keeps the others
            user.field_visibility = {**(user.field_visibility or {}), **data.fieldVisibility}
        if data.photoRefused is not None:
            user.photo_refused = data.photoRefused
        if data.videoRefused is not None:
            user.video_refused = data.videoRefused
        if data.role is not None:
            user.role = data.role
        if data.status is not None:
            user.status = data.status
        
        user.updated_at = datetime.now(timezone.utc)
        self._record_update(actor, user, snapshot)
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
            self._send_guest_promoted_email(user, actor)
        
        return self._user_to_dict(user)
    
    def suspend_user(self, user_id: str, current_user_role: str, actor: Optional[User] = None) -> Optional[UserResponse]:
        """
        Suspend a user.
        
        Args:
            user_id: ID of user to suspend
            current_user_role: Role of the current user performing the action
        
        Returns:
            UserResponse if successful, None if user not found
        
        Raises:
            ValueError: If trying to suspend an admin without super_admin role
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        # Check if trying to suspend an admin
        if user.role in ["admin", "super_admin"] and current_user_role != "super_admin":
            raise ValueError("Seuls les super administrateurs peuvent suspendre d'autres administrateurs")
        
        user.status = "suspended"
        user.updated_at = datetime.now(timezone.utc)
        AuditService(self.db).record(
            actor, AuditAction.USER_SUSPENDED, "user", str(user.id),
            target_label=user.email, before={"status": "active"}, after={"status": "suspended"},
        )
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        
        # Send email notification to the suspended user
        try:
            email_service = EmailService()
            email_service.send_account_suspended_email(
                to_email=user.email,
                to_name=f"{user.first_name} {user.last_name}"
            )
        except Exception as e:
            # Log error but don't fail the suspension if email fails
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to send suspension email to {user.email}: {str(e)}")
        
        return self._user_to_dict(user)
    
    def unsuspend_user(self, user_id: str, current_user_role: str, actor: Optional[User] = None) -> Optional[UserResponse]:
        """
        Unsuspend a user (reactivate their account).
        
        Args:
            user_id: ID of user to unsuspend
            current_user_role: Role of the current user performing the action
        
        Returns:
            UserResponse if successful, None if user not found
        
        Raises:
            ValueError: If trying to unsuspend an admin without super_admin role, or if user is not suspended
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        # Check if user is actually suspended
        if user.status != "suspended":
            raise self.StatusConflict("L'utilisateur n'est pas suspendu")
        
        # Check if trying to unsuspend an admin
        if user.role in ["admin", "super_admin"] and current_user_role != "super_admin":
            raise ValueError("Seuls les super administrateurs peuvent réactiver d'autres administrateurs")
        
        user.status = "active"
        user.updated_at = datetime.now(timezone.utc)
        AuditService(self.db).record(
            actor, AuditAction.USER_REACTIVATED, "user", str(user.id),
            target_label=user.email, before={"status": "suspended"}, after={"status": "active"},
        )
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        
        # Send email notification to the unsuspended user
        try:
            email_service = EmailService()
            email_service.send_account_unsuspended_email(
                to_email=user.email,
                to_name=f"{user.first_name} {user.last_name}"
            )
        except Exception as e:
            # Log error but don't fail the unsuspension if email fails
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to send unsuspension email to {user.email}: {str(e)}")
        
        return self._user_to_dict(user)
    
    def upgrade_guest_to_member(self, user_id: str, actor: Optional[User] = None) -> Optional[UserResponse]:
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
            raise self.StatusConflict("Seuls les invités peuvent être promus membres")
        
        user.role = "member"
        user.updated_at = datetime.now(timezone.utc)
        self.db.add(GuestDecision(user_id=user.id, decision="validated", decided_by=actor.id if actor else None))
        AuditService(self.db).record(
            actor, AuditAction.USER_PROMOTED, "user", str(user.id),
            target_label=user.email, before={"role": "guest"}, after={"role": "member"},
        )
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        self._send_guest_promoted_email(user, actor)
        return self._user_to_dict(user)
    
    def remove_member(self, user_id: str, current_user_role: str, actor: Optional[User] = None) -> Optional[User]:
        """Take a member out of the association (status "left"): they can no longer log in, but their
        history is kept, unlike delete_user. None when the person does not exist.

        Raises:
            ValueError: removing an admin without being super_admin, or removing a guest
            StatusConflict: already left
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        if user.role == "guest":
            raise ValueError("Un invité ne se retire pas : son accès prend fin tout seul")
        if user.role in ["admin", "super_admin"] and current_user_role != "super_admin":
            raise ValueError("Seuls les super administrateurs peuvent retirer d'autres administrateurs")
        if user.status == "left":
            raise self.StatusConflict("Ce membre a déjà été retiré")

        before = {"status": user.status}
        user.status = "left"
        user.updated_at = datetime.now(timezone.utc)
        AuditService(self.db).record(
            actor, AuditAction.USER_REMOVED, "user", str(user.id),
            target_label=user.email, before=before, after={"status": "left"},
        )
        self.db.commit()
        self.db.refresh(user)
        self._invalidate_cache()
        return user

    def delete_user(self, user_id: str, current_user_role: str, actor: Optional[User] = None) -> bool:
        """
        Delete a user.
        
        Args:
            user_id: ID of user to delete
            current_user_role: Role of the current user performing the action
        
        Returns:
            True if successful, False if user not found
        
        Raises:
            ValueError: If trying to delete an admin without super_admin role
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return False
        
        # Check if trying to delete an admin
        if user.role in ["admin", "super_admin"] and current_user_role != "super_admin":
            raise ValueError("Seuls les super administrateurs peuvent supprimer d'autres administrateurs")
        
        AuditService(self.db).record(
            actor, AuditAction.USER_DELETED, "user", str(user.id),
            target_label=user.email, before={"role": user.role, "status": user.status},
        )
        self.db.delete(user)
        self.db.commit()
        self._invalidate_cache()
        return True
    
    # Fields whose values go in the audit trail. Everything else only has its name recorded,
    # so the trail does not become a second copy of the members personal data.
    _AUDITED_VALUES = ("role", "status", "email")
    _AUDITED_NAMES = {
        "firstName": "first_name",
        "lastName": "last_name",
        "phone": "phone",
        "address": "address",
        "postalCode": "postal_code",
        "city": "city",
        "bio": "bio",
        "avatar": "avatar_url",
        "dateOfBirth": "date_of_birth",
        "emergencyContactName": "emergency_contact_name",
        "emergencyContactPhone": "emergency_contact_phone",
        "jobTitle": "job_title",
        "socialLinks": "social_links",
        "skills": "skills",
        "fieldVisibility": "field_visibility",
        "photoRefused": "photo_refused",
        "videoRefused": "video_refused",
    }

    def _audited_snapshot(self, user: User) -> dict:
        columns = list(self._AUDITED_VALUES) + list(self._AUDITED_NAMES.values())
        return {column: getattr(user, column) for column in columns}

    def _record_update(self, actor: Optional[User], user: User, before: dict) -> None:
        """Trace an admin edit: values for role, status and email, field names for the rest.
        Nothing is written when the edit changed nothing."""
        old_values = {k: before[k] for k in self._AUDITED_VALUES if before[k] != getattr(user, k)}
        new_values = {k: getattr(user, k) for k in old_values}
        changed_names = sorted(
            name for name, column in self._AUDITED_NAMES.items() if before[column] != getattr(user, column)
        )
        if not old_values and not changed_names:
            return
        if changed_names:
            new_values["changedFields"] = changed_names
        AuditService(self.db).record(
            actor, AuditAction.USER_UPDATED, "user", str(user.id),
            target_label=user.email, before=old_values, after=new_values,
        )

    def _user_to_dict(self, user: User, include_history: bool = False) -> UserResponse:
        """
        Convert User model to UserResponse with stats and optionally history.
        
        Args:
            user: User model instance
            include_history: If True, includes poll history, feedbacks history, and session attendance history
        """
        # Calculate user stats
        # Count only completed sessions that the user actually attended
        sessions_count = self.db.query(SessionRegistration).join(
            Session,
            SessionRegistration.session_id == Session.id
        ).filter(
            and_(
                SessionRegistration.user_id == user.id,
                Session.status == "completed",
                SessionRegistration.attended == True
            )
        ).count()
        
        feedbacks_count = self.db.query(Feedback).filter(
            Feedback.submitted_by == user.id
        ).count()
        
        themes_count = self.db.query(Theme).filter(
            Theme.submitted_by == user.id
        ).count()
        
        # Build full name
        name = f"{user.first_name} {user.last_name}".strip()
        
        # Get history data if requested
        poll_history = None
        feedbacks_history = None
        session_attendance_history = None
        
        if include_history:
            # Poll history: Get all polls user voted on with their choices
            # Use eager loading to avoid N+1 queries
            from sqlalchemy.orm import joinedload
            from app.models.poll import PollQuestion
            
            poll_votes = self.db.query(PollVote).options(
                joinedload(PollVote.poll),
                joinedload(PollVote.option)
            ).filter(
                PollVote.user_id == user.id
            ).order_by(PollVote.voted_at.desc()).all()
            
            if poll_votes:
                poll_history = []
                # Group votes by poll
                polls_dict = {}
                user_selected_option_ids = {}  # Track which options user selected per poll
                poll_ids_seen = set()
                
                # Get all unique poll IDs
                poll_ids = list(set(vote.poll_id for vote in poll_votes))
                
                # Batch load all polls with questions and options
                polls_with_data = {}
                if poll_ids:
                    polls = self.db.query(Poll).options(
                        joinedload(Poll.questions).joinedload(PollQuestion.options)
                    ).filter(Poll.id.in_(poll_ids)).all()
                    
                    for poll in polls:
                        polls_with_data[str(poll.id)] = poll
                
                for vote in poll_votes:
                    poll_id = str(vote.poll_id)
                    if poll_id not in polls_dict:
                        poll = polls_with_data.get(poll_id)
                        if poll:
                            # Collect all options from all questions (already eager loaded)
                            all_options = []
                            questions_text = []
                            for question in sorted(poll.questions, key=lambda x: x.order_index):
                                for opt in sorted(question.options, key=lambda x: x.order_index):
                                    all_options.append(opt)
                                questions_text.append(question.question)
                            
                            # Use first question or title as display text
                            poll_question_text = questions_text[0] if questions_text else poll.title
                            
                            polls_dict[poll_id] = {
                                "pollId": poll_id,
                                "pollTitle": poll.title,
                                "pollQuestion": poll_question_text,
                                "votedAt": vote.voted_at,
                                "allChoices": [],
                                "userChoices": []
                            }
                            
                            # Initialize all choices
                            user_selected_option_ids[poll_id] = set()
                            
                            # Add all options
                            for opt in all_options:
                                polls_dict[poll_id]["allChoices"].append({
                                    "optionId": str(opt.id),
                                    "optionLabel": opt.label
                                })
                        else:
                            continue
                    else:
                        # Update votedAt to earliest vote time for this poll
                        if vote.voted_at and (polls_dict[poll_id]["votedAt"] is None or vote.voted_at < polls_dict[poll_id]["votedAt"]):
                            polls_dict[poll_id]["votedAt"] = vote.voted_at
                    
                    # Track user's selected option (already eager loaded)
                    option = vote.option
                    if option:
                        option_id_str = str(option.id)
                        if option_id_str not in user_selected_option_ids[poll_id]:
                            user_selected_option_ids[poll_id].add(option_id_str)
                            polls_dict[poll_id]["userChoices"].append({
                                "optionId": option_id_str,
                                "optionLabel": option.label
                            })
                
                # Convert to list and format dates
                poll_history = []
                for poll_data in polls_dict.values():
                    poll_history.append({
                        "pollId": poll_data["pollId"],
                        "pollTitle": poll_data["pollTitle"],
                        "pollQuestion": poll_data["pollQuestion"],
                        "votedAt": poll_data["votedAt"].isoformat() if poll_data["votedAt"] else None,
                        "allChoices": poll_data["allChoices"],
                        "userChoices": poll_data["userChoices"]
                    })
            
            # Feedbacks history: Get all feedbacks submitted by user
            feedbacks = self.db.query(Feedback).filter(
                Feedback.submitted_by == user.id
            ).order_by(Feedback.submitted_at.desc()).all()
            
            if feedbacks:
                feedbacks_history = []
                for feedback in feedbacks:
                    feedbacks_history.append({
                        "id": str(feedback.id),
                        "category": feedback.category,
                        "type": feedback.type,
                        "subject": feedback.subject,
                        "message": feedback.message,
                        "anonymous": feedback.anonymous,
                        "status": feedback.status,
                        "rating": feedback.rating,
                        "sessionId": str(feedback.session_id) if feedback.session_id else None,
                        "submittedAt": feedback.submitted_at.isoformat() if feedback.submitted_at else None
                    })
            
            # Session attendance history: Get all sessions user registered for
            # Use eager loading to avoid N+1 queries
            registrations = self.db.query(SessionRegistration).options(
                joinedload(SessionRegistration.session)
            ).filter(
                SessionRegistration.user_id == user.id
            ).order_by(SessionRegistration.registered_at.desc()).all()
            
            if registrations:
                session_attendance_history = []
                for reg in registrations:
                    session = reg.session  # Already eager loaded
                    if session:
                        session_attendance_history.append({
                            "sessionId": str(session.id),
                            "sessionTitle": session.title,
                            "sessionDate": session.date.isoformat() if session.date else None,
                            "startTime": session.start_time.strftime("%H:%M:%S") if session.start_time else None,
                            "endTime": session.end_time.strftime("%H:%M:%S") if session.end_time else None,
                            "status": session.status,
                            "registeredAt": reg.registered_at.isoformat() if reg.registered_at else None,
                            "attended": reg.attended,
                            "rating": reg.rating,
                            "comment": reg.comment
                        })
        
        return UserResponse(
            id=str(user.id),
            email=user.email,
            firstName=user.first_name,
            lastName=user.last_name,
            name=name,
            phone=user.phone,
            address=user.address,
            postalCode=user.postal_code,
            city=user.city,
            bio=user.bio,
            avatar=user.avatar_url,
            role=user.role,
            status=user.status,
            sessionsCount=sessions_count,
            feedbacksCount=feedbacks_count,
            themesCount=themes_count,
            memberSince=user.member_since.isoformat() if user.member_since else None,
            createdAt=user.created_at.isoformat() if user.created_at else None,
            updatedAt=user.updated_at.isoformat() if user.updated_at else None,
            lastLogin=user.last_login.isoformat() if user.last_login else None,
            pollHistory=poll_history,
            feedbacksHistory=feedbacks_history,
            sessionAttendanceHistory=session_attendance_history,
            dateOfBirth=user.date_of_birth.isoformat() if user.date_of_birth else None,
            emergencyContactName=user.emergency_contact_name,
            emergencyContactPhone=user.emergency_contact_phone,
            jobTitle=user.job_title,
            socialLinks=user.social_links or [],
            skills=user.skills or [],
            fieldVisibility=effective_visibility(user),
            photoRefused=user.photo_refused,
            videoRefused=user.video_refused,
            profileComplete=not missing_required_fields(user),
            missingFields=missing_required_fields(user),
        )
