from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.services.obligation_service import ObligationService

router = APIRouter()


@router.get("", response_model=APIResponse)
async def get_obligations(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """What the logged in person still has to do before the rest of the API opens: profile fields to
    fill and forms to accept (with their text). Always reachable, even while blocked."""
    pending = ObligationService(db).pending(current_user) if current_user.role != "guest" else []
    return APIResponse(success=True, data={"complete": not pending, "pending": pending})


@router.post("/forms/{key}/accept", response_model=APIResponse)
async def accept_form(key: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Accept the current version of a required form. The date is recorded; repeating is harmless."""
    if not ObligationService(db).accept_form(current_user, key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Formulaire introuvable")
    return APIResponse(success=True, message="Formulaire accepté")
