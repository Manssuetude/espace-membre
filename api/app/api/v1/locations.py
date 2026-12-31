from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.schemas.common import APIResponse
from app.services.location_service import LocationService

router = APIRouter()


@router.get("", response_model=APIResponse)
async def get_locations(
    search: Optional[str] = Query(None, description="Search in address"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """
    Get all locations with filtering and pagination.
    """
    service = LocationService(db)
    result = service.get_locations(search=search, page=page, limit=limit)
    
    return APIResponse(
        success=True,
        data=result.model_dump()
    )


@router.get("/{location_id}", response_model=APIResponse)
async def get_location(
    location_id: str,
    db: Session = Depends(get_db)
):
    """
    Get location by ID.
    """
    service = LocationService(db)
    location = service.get_location_by_id(location_id)
    
    if not location:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Location not found"
        )
    
    return APIResponse(
        success=True,
        data=location.model_dump()
    )


