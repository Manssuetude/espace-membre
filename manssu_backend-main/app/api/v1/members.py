from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.permissions import BUREAU, INTEGRATION, SECRETARIAT, admin_or_commission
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
    status: Optional[Literal["active", "suspended"]] = Query(None, description="Account status"),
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
