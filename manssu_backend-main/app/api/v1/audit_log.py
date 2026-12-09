from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_admin
from app.schemas.common import APIResponse
from app.services.audit_service import AuditService

router = APIRouter()


@router.get("", response_model=APIResponse)
async def list_audit_log(
    targetId: Optional[str] = Query(None, description="Only entries about this target (a member id)"),
    action: Optional[str] = Query(None, description="Only this action type, e.g. user.suspended"),
    actorId: Optional[str] = Query(None, description="Only actions done by this admin"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin),
):
    """
    Read the admin audit trail, newest first (admins only). The trail is append only:
    there is deliberately no way to edit or delete an entry through the API.
    """
    result = AuditService(db).list_entries(
        target_id=targetId, action=action, actor_id=actorId, page=page, limit=limit
    )
    return APIResponse(success=True, data=result.model_dump())
