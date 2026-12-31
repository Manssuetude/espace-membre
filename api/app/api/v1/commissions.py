from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.schemas.commission import (
    CreateApplicationRequest,
)
from app.services.commission_service import CommissionService


router = APIRouter()


# ============ Static Routes (must come before dynamic routes) ============


@router.get("", response_model=APIResponse)
async def list_commissions(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status: active, archived"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    List all commissions.
    """
    service = CommissionService(db)
    result = service.get_commissions(
        status=status_filter, page=page, limit=limit, current_user_id=str(current_user.id)
    )
    return APIResponse(success=True, data=result.model_dump())


# ============ /me Routes (must come before /{commission_id} routes) ============


@router.get("/me", response_model=APIResponse)
async def get_my_commissions(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Get commissions the current user is a member of.
    """
    service = CommissionService(db)
    result = service.get_my_commissions(str(current_user.id))
    return APIResponse(success=True, data=[c.model_dump(by_alias=True) for c in result])


@router.get("/me/applications", response_model=APIResponse)
async def get_my_applications(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Get the current user's commission applications.
    """
    service = CommissionService(db)
    result = service.get_my_applications(str(current_user.id))
    return APIResponse(success=True, data=[a.model_dump(by_alias=True) for a in result])


# ============ Dynamic Routes with {commission_id} ============


@router.get("/{commission_id}", response_model=APIResponse)
async def get_commission(
    commission_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Get commission details. The applications of other members are never included: they are
    decided in the Espace Bureau (EB-023).
    """
    service = CommissionService(db)
    result = service.get_commission_by_id(
        commission_id,
        current_user_id=str(current_user.id),
    )
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Commission not found"
        )
    return APIResponse(success=True, data=result.model_dump(by_alias=True))


# ============ Application decisions ============
# EM-026: an application is approved or rejected in the Espace Bureau (EB-023). The EM
# only lets a member apply, withdraw and read their own applications.


# ============ Apply to Commission ============


@router.post("/{commission_id}/apply", response_model=APIResponse)
async def apply_to_commission(
    commission_id: str,
    data: CreateApplicationRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Apply to join a commission.
    """
    service = CommissionService(db)
    result, error = service.apply_to_commission(
        commission_id, str(current_user.id), data
    )
    if error:
        if error == "Commission not found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=error)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return APIResponse(
        success=True,
        data=result.model_dump(by_alias=True),
        message="Candidature soumise avec succès",
    )


@router.delete("/{commission_id}/apply", response_model=APIResponse)
async def withdraw_application(
    commission_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Withdraw a pending application.
    """
    service = CommissionService(db)
    success, error = service.withdraw_application(commission_id, str(current_user.id))
    if error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=error)
    return APIResponse(success=True, message="Candidature retirée avec succès")
