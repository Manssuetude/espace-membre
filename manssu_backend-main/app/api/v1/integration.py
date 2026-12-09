from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.permissions import INTEGRATION, SECRETARIAT, admin_or_commission
from app.database import get_db
from app.schemas.common import APIResponse
from app.services.integration_service import IntegrationService

router = APIRouter()

# The Integration commission decides on guests; admins keep the right for recovery
integration_manager = admin_or_commission(INTEGRATION)
# Confirming a new member is shared with the Secretariat, who handles the contribution start
confirm_manager = admin_or_commission(INTEGRATION, SECRETARIAT)


class RefuseRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500, description="Why the guest is refused")


@router.get("/guests", response_model=APIResponse)
async def list_guests(
    sessionId: Optional[UUID] = Query(None, description="Only guests invited to this séance"),
    decision: Optional[Literal["pending", "validated", "refused"]] = Query(None),
    db: Session = Depends(get_db),
    current_user=Depends(integration_manager),
):
    """
    Active guests for the Integration page: the séances they were invited to, how many of the 3
    allowed they attended, the mini profile written by their sponsor and the decision taken so far.
    Contact details are not returned.
    """
    guests = IntegrationService(db).list_guests(str(sessionId) if sessionId else None, decision)
    return APIResponse(success=True, data=guests)


@router.post("/guests/{user_id}/validate", response_model=APIResponse)
async def validate_guest(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(integration_manager),
):
    """Validate a guest: they become a member, the welcome mail goes out and the decision is traced."""
    try:
        result = IntegrationService(db).validate(str(user_id), current_user)
    except IntegrationService.NotAGuest as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invité introuvable")
    return APIResponse(success=True, data=result, message="Invité validé, il devient membre")


@router.post("/guests/{user_id}/refuse", response_model=APIResponse)
async def refuse_guest(
    user_id: UUID,
    data: RefuseRequest,
    db: Session = Depends(get_db),
    current_user=Depends(integration_manager),
):
    """Refuse a guest. They are not promoted, the reason and the decider are kept, and it is traced."""
    try:
        result = IntegrationService(db).refuse(str(user_id), data.reason, current_user)
    except IntegrationService.NotAGuest as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invité introuvable")
    return APIResponse(success=True, data=result, message="Invité refusé")


@router.post("/members/{user_id}/confirm", response_model=APIResponse)
async def confirm_member(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(confirm_manager),
):
    """Confirm a validated member's membership: the second welcome mail goes out. Traced; once only."""
    try:
        result = IntegrationService(db).confirm_membership(str(user_id), current_user)
    except (IntegrationService.NotConfirmable, IntegrationService.AlreadyConfirmed) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membre introuvable")
    return APIResponse(success=True, data=result, message="Adhésion confirmée")
