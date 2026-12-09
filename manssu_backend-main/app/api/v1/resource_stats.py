from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_admin
from app.schemas.common import APIResponse
from app.services.resource_stats_service import ResourceStatsService

router = APIRouter()


@router.get("/resources", response_model=APIResponse)
async def stats_per_resource(
    dateFrom: Optional[date] = Query(None, description="Only openings from this day"),
    dateTo: Optional[date] = Query(None, description="Only openings up to this day, included"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin),
):
    """Every approved resource with its number of openings and of distinct members, the most opened
    first (admins only)."""
    return APIResponse(success=True, data=ResourceStatsService(db).per_resource(dateFrom, dateTo, page, limit))


@router.get("/resources/{resource_id}/members", response_model=APIResponse)
async def members_of_resource(
    resource_id: UUID,
    dateFrom: Optional[date] = Query(None),
    dateTo: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin),
):
    """Which members opened a resource, and how many times (admins only)."""
    rows = ResourceStatsService(db).members_of_resource(str(resource_id), dateFrom, dateTo)
    if rows is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ressource introuvable")
    return APIResponse(success=True, data=rows)


@router.get("/members/{user_id}", response_model=APIResponse)
async def resources_of_member(
    user_id: UUID,
    dateFrom: Optional[date] = Query(None),
    dateTo: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin),
):
    """Which resources a member opened, and how many times (admins only)."""
    rows = ResourceStatsService(db).resources_of_member(str(user_id), dateFrom, dateTo)
    if rows is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membre introuvable")
    return APIResponse(success=True, data=rows)
