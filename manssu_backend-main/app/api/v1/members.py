from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from fastapi import HTTPException, status as http_status
from app.core.permissions import BUREAU, INTEGRATION, SECRETARIAT, admin_or_commission
from app.services.user_service import UserService
from app.database import get_db
from app.schemas.common import APIResponse
from app.services.member_management_service import (
    XLSX_MEDIA_TYPE,
    MemberFilters,
    MemberManagementService,
)

router = APIRouter()

# Read access shared by the admins, the Secretariat, the Bureau and the Integration commission
members_reader = admin_or_commission(SECRETARIAT, BUREAU, INTEGRATION)


def _filters(
    status: Optional[Literal["active", "suspended", "left"]] = Query(None, description="Account status"),
    role: Optional[Literal["member", "admin"]] = Query(None, description="admin includes super admins"),
    leader: bool = Query(False, description="Only leaders of an active commission"),
    search: Optional[str] = Query(None, description="Name or email"),
) -> MemberFilters:
    return MemberFilters(status=status, role=role, leader=leader, search=search)


@router.get("", response_model=APIResponse)
async def list_members(
    filters: MemberFilters = Depends(_filters),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(members_reader),
):
    """
    Members for the management page: alphabetical, filterable, paginated, with commission
    badges and global counters. Guests are never listed and contact details are not returned.
    """
    result = MemberManagementService(db).list_members(filters, page, limit)
    return APIResponse(success=True, data=result)


@router.get("/export")
async def export_members(
    filters: MemberFilters = Depends(_filters),
    db: Session = Depends(get_db),
    current_user=Depends(members_reader),
):
    """The same list as an Excel file, following the current filters, without pagination."""
    service = MemberManagementService(db)
    return Response(
        content=service.export_xlsx(filters),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{service.export_filename()}"'},
    )


# Suspending, reactivating and removing: the Secretariat and the Integration commission (decided
# on 7 December), plus admins. Admin accounts stay out of reach of the commissions.
status_manager = admin_or_commission(SECRETARIAT, INTEGRATION)


def _status_change(db: Session, actor, user_id: UUID, change: str) -> APIResponse:
    service = UserService(db)
    try:
        if change == "suspend":
            updated = service.suspend_user(str(user_id), actor.role, actor=actor)
        elif change == "reactivate":
            updated = service.unsuspend_user(str(user_id), actor.role, actor=actor)
        else:
            updated = service.remove_member(str(user_id), actor.role, actor=actor)
    except UserService.StatusConflict as exc:
        raise HTTPException(status_code=http_status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Membre introuvable")
    messages = {"suspend": "Membre suspendu", "reactivate": "Membre réactivé", "remove": "Membre retiré"}
    return APIResponse(
        success=True,
        data={"id": str(updated.id), "status": updated.status},
        message=messages[change],
    )


@router.post("/{user_id}/suspend", response_model=APIResponse)
async def suspend_member(user_id: UUID, db: Session = Depends(get_db), current_user=Depends(status_manager)):
    """Suspend a member (Secretariat, Integration, admins). Traced in the audit trail."""
    return _status_change(db, current_user, user_id, "suspend")


@router.post("/{user_id}/reactivate", response_model=APIResponse)
async def reactivate_member(user_id: UUID, db: Session = Depends(get_db), current_user=Depends(status_manager)):
    """Lift a suspension. Traced in the audit trail."""
    return _status_change(db, current_user, user_id, "reactivate")


@router.post("/{user_id}/remove", response_model=APIResponse)
async def remove_member(user_id: UUID, db: Session = Depends(get_db), current_user=Depends(status_manager)):
    """Take a member out of the association (status "left"). The account is locked, the history kept."""
    return _status_change(db, current_user, user_id, "remove")
