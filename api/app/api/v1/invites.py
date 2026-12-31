from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.schemas.invite import ValidateInviteResponse, CreateInvitationRequestRequest
from app.services.invite_service import InviteService

# Côté membre et invité seulement : les invitations et la réponse aux demandes sont dans l'Espace
# Bureau (EB-037, EB-112, EM-026).
router = APIRouter()


@router.get("/validate/{code}", response_model=ValidateInviteResponse)
async def validate_invite_code(
    code: str,
    db: Session = Depends(get_db)
):
    """
    Validate an invite code (Public endpoint).
    Returns validation result with session info if valid.
    """
    service = InviteService(db)
    result = service.validate_invite_code(code)
    return result


@router.post("/requests", response_model=APIResponse)
async def create_invitation_request(
    data: CreateInvitationRequestRequest,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Create an invitation request (Member only).
    
    Members can request to invite someone to a session. The request will be reviewed by admins.
    """
    # Only members can create requests (not guests, admins can directly create invites)
    if current_user.role not in ["member", "admin", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seuls les membres peuvent créer des demandes d'invitation"
        )
    
    service = InviteService(db)
    
    try:
        request = service.create_invitation_request(
            email=data.email,
            full_name=data.fullName,
            reason=data.reason,
            session_id=data.sessionId,
            requested_by=str(current_user.id)
        )
        
        return APIResponse(
            success=True,
            message="Demande d'invitation créée avec succès. Elle sera examinée par le Bureau.",
            data=request.dict()
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/requests/me", response_model=APIResponse)
async def list_my_invitation_requests(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """The invitation requests of the connected member, with the answer of the Bureau and the
    reason of a refusal (EM-074). Never who answered."""
    if current_user.role == "guest":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Réservé aux membres")
    requests = InviteService(db).get_my_invitation_requests(str(current_user.id))
    return APIResponse(success=True, data=[r.model_dump() for r in requests])
