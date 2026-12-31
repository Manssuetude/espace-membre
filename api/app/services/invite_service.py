from sqlalchemy.orm import Session
from sqlalchemy import and_
from datetime import datetime

from app.models.session_invite import SessionInvite
from app.models.invitation_request import InvitationRequest
from app.models.session import Session
from app.models.user import User
from app.core.config import settings
from app.services.email_service import ResendEmailService
from app.services.guest_limit import ensure_guest_can_be_invited
from app.schemas.invite import ValidateInviteResponse, InvitationRequestResponse, MyInvitationRequestResponse
from app.services.invitation_refusals import refusal_reasons



class InviteService:
    def __init__(self, db: Session):
        self.db = db
        self.email_service = ResendEmailService()
    
    def validate_invite_code(self, code: str) -> ValidateInviteResponse:
        """
        Validate an invite code.
        
        Args:
            code: Invite code to validate
            
        Returns:
            ValidateInviteResponse with validation result
        """
        invite = self.db.query(SessionInvite).filter(SessionInvite.code == code).first()
        
        if not invite:
            return ValidateInviteResponse(
                valid=False,
                message="Code d'invitation invalide"
            )
        
        # Check if already used
        if invite.status == "used":
            return ValidateInviteResponse(
                valid=False,
                message="Cette invitation a déjà été utilisée"
            )
        
        # Check if cancelled
        if invite.status == "cancelled":
            return ValidateInviteResponse(
                valid=False,
                message="Cette invitation a été annulée"
            )
        
        # Check if expired
        if invite.expires_at < datetime.utcnow():
            # Update status to expired
            invite.status = "expired"
            self.db.commit()
            return ValidateInviteResponse(
                valid=False,
                message="Cette invitation a expiré"
            )
        
        # Get session title
        session = self.db.query(Session).filter(Session.id == invite.session_id).first()
        session_title = session.title if session else None
        
        return ValidateInviteResponse(
            valid=True,
            email=invite.email,
            sessionId=str(invite.session_id),
            sessionTitle=session_title,
            expiresAt=invite.expires_at.isoformat()
        )
    
    def mark_invite_used(self, code: str, user_id: str) -> bool:
        """
        Mark an invite as used.
        
        Args:
            code: Invite code
            user_id: User ID who used the invite
            
        Returns:
            True if marked, False if not found
        """
        invite = self.db.query(SessionInvite).filter(SessionInvite.code == code).first()
        if not invite:
            return False
        
        invite.status = "used"
        invite.used_at = datetime.utcnow()
        invite.used_by = user_id
        self.db.commit()
        return True
    
    def _check_invitation_request(self, email: str, session_id: str) -> None:
        """Refuses a request for an unknown session, a member's address or a pending duplicate."""
        # Check if session exists
        session = self.db.query(Session).filter(Session.id == session_id).first()
        if not session:
            raise ValueError("Session introuvable")
        
        # Check if user already exists and is member/admin (not guest)
        existing_user = self.db.query(User).filter(User.email == email).first()
        if existing_user and existing_user.role in ["member", "admin", "super_admin"]:
            raise ValueError("Un utilisateur avec cet email existe déjà en tant que membre ou administrateur")
        # Said at once to the member: the invitation could not be sent anyway.
        ensure_guest_can_be_invited(self.db, email)
        
        # Check if there's already a pending request for this email and session
        pending_request = self.db.query(InvitationRequest).filter(
            and_(
                InvitationRequest.email == email,
                InvitationRequest.session_id == session_id,
                InvitationRequest.status == "pending"
            )
        ).first()
        
        if pending_request:
            raise ValueError("Une demande d'invitation en attente existe déjà pour cet email et cette session")

    def create_invitation_request(
        self,
        email: str,
        full_name: str,
        reason: str,
        session_id: str,
        requested_by: str
    ) -> InvitationRequestResponse:
        """
        Create an invitation request from a member.
        
        Args:
            email: Email address to invite
            full_name: Full name of the person to invite
            reason: Reason why the member wants to invite this person
            session_id: Session ID to invite to
            requested_by: Member user ID who requested the invite
            
        Returns:
            InvitationRequestResponse with request details
            
        Raises:
            ValueError: If session not found, user already exists as member/admin, or pending request exists
        """
        self._check_invitation_request(email, session_id)

        # Create request
        request = InvitationRequest(
            email=email,
            full_name=full_name,
            reason=reason,
            session_id=session_id,
            requested_by=requested_by,
            status="pending"
        )
        self.db.add(request)
        self.db.commit()
        self.db.refresh(request)
        
        # The Bureau sees the request in the Espace Bureau (EB-112): no mail to the v1 admins (EM-026).
        # Send confirmation email to the requester
        self._send_request_created_confirmation(request)
        
        return self._invitation_request_to_response(request)
    
    def _send_request_created_confirmation(self, request: InvitationRequest):
        """Send confirmation email to the requester when their invitation request is created"""
        requester = self.db.query(User).filter(User.id == request.requested_by).first()
        if not requester:
            return
        
        # Get session title
        session = self.db.query(Session).filter(Session.id == request.session_id).first()
        session_title = session.title if session else "Session inconnue"
        
        subject = f"Confirmation de votre demande d'invitation - {settings.RESEND_FROM_NAME}"
        html_content = self.email_service._render_notification_template(
            name=f"{requester.first_name} {requester.last_name}",
            title="Demande d'invitation créée",
            message="Votre demande d'invitation a été créée avec succès et sera examinée par un administrateur.",
            details={
                "Email de l'invité": request.email,
                "Nom complet": request.full_name,
                "Session": session_title,
                "Raison": request.reason
            },
            custom_content="<p style='color: #6b7280; font-size: 14px; margin-top: 20px;'>Vous recevrez une notification par email une fois qu'un administrateur aura examiné votre demande.</p>"
        )
        self.email_service._send_email(
            to_email=requester.email,
            to_name=f"{requester.first_name} {requester.last_name}",
            subject=subject,
            html_content=html_content,
            tags=["invitation_request", "confirmation", "created"]
        )
    
    def _invitation_request_to_response(self, request: InvitationRequest) -> InvitationRequestResponse:
        """Convert InvitationRequest to InvitationRequestResponse"""
        # Get session title
        session = self.db.query(Session).filter(Session.id == request.session_id).first()
        session_title = session.title if session else None
        
        # Get requester name
        requester_name = None
        if request.requested_by:
            requester = self.db.query(User).filter(User.id == request.requested_by).first()
            if requester:
                requester_name = f"{requester.first_name} {requester.last_name}"
        
        return InvitationRequestResponse(
            id=str(request.id),
            email=request.email,
            fullName=request.full_name,
            reason=request.reason,
            sessionId=str(request.session_id),
            sessionTitle=session_title,
            requestedBy=str(request.requested_by),
            requestedByName=requester_name,
            status=request.status,
            reviewedAt=request.reviewed_at.isoformat() if request.reviewed_at else None,
            createdAt=request.created_at.isoformat(),
            updatedAt=request.updated_at.isoformat()
        )

    def get_my_invitation_requests(self, user_id: str) -> list[MyInvitationRequestResponse]:
        """The requests of a member, newest first, with the reason of a refusal (EM-074)."""
        requests = (
            self.db.query(InvitationRequest)
            .filter(InvitationRequest.requested_by == user_id)
            .order_by(InvitationRequest.created_at.desc(), InvitationRequest.id)
            .all()
        )
        refused = [r.id for r in requests if r.status == "rejected"]
        reasons = refusal_reasons(self.db, refused) if refused else {}
        session_ids = {r.session_id for r in requests}
        titles = dict(self.db.query(Session.id, Session.title).filter(Session.id.in_(session_ids)).all()) if session_ids else {}
        return [
            MyInvitationRequestResponse(
                id=str(r.id),
                email=r.email,
                fullName=r.full_name,
                sessionId=str(r.session_id),
                sessionTitle=titles.get(r.session_id),
                status=r.status,
                reviewedAt=r.reviewed_at.isoformat() if r.reviewed_at else None,
                refusalReason=reasons.get(str(r.id)) if r.status == "rejected" else None,
                createdAt=r.created_at.isoformat(),
            )
            for r in requests
        ]
