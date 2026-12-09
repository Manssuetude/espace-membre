from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.permissions import BUREAU, SECRETARIAT, admin_or_commission
from app.database import get_db
from app.schemas.common import APIResponse
from app.services.pilotage_service import PilotageService

router = APIRouter()

# Level 1 is the Bureau's view; level 2 is shared with the Secretariat
association_reader = admin_or_commission(BUREAU)
secretariat_reader = admin_or_commission(SECRETARIAT, BUREAU)


@router.get("/association", response_model=APIResponse)
async def association_dashboard(db: Session = Depends(get_db), current_user=Depends(association_reader)):
    """Level 1, the health of the association as a whole (admins and the Bureau). Every figure carries the
    API list it counts in `drilldown`."""
    return APIResponse(success=True, data=PilotageService(db).association())


@router.get("/secretariat", response_model=APIResponse)
async def secretariat_dashboard(db: Session = Depends(get_db), current_user=Depends(secretariat_reader)):
    """Level 2, members and absences (admins, the Secretariat and the Bureau): what the Secretariat has
    to act on, and the attendance trend of the last séances."""
    return APIResponse(success=True, data=PilotageService(db).secretariat())
