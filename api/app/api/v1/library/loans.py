"""Routes of the loans (EM-087), mounted by app/api/v1/library/__init__.py."""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.services.library_service import LibraryService
from app.api.v1.library.access import _ensure_library_member

router = APIRouter()


@router.get("/loans/id/{loan_id}", response_model=APIResponse)
async def get_loan(
    loan_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    loan = service.get_loan_by_id(loan_id)
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Loan not found",
        )

    is_admin = current_user.role in ["admin", "super_admin"]
    if not is_admin and str(current_user.id) not in [loan.ownerId, loan.borrowerId]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this loan",
        )

    return APIResponse(success=True, data=loan.model_dump())


@router.get("/loans/me", response_model=APIResponse)
async def get_my_loans(
    status_filter: Optional[str] = Query("all", alias="status", description="Filter by status"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    result = service.get_my_loans(
        user_id=str(current_user.id),
        role=current_user.role,
        status=status_filter,
        page=page,
        limit=limit,
    )
    return APIResponse(success=True, data=result.model_dump())


@router.post("/loans/{loan_id}/confirm-handover/owner", response_model=APIResponse)
async def confirm_handover_owner(
    loan_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        loan = service.confirm_handover_owner(
            loan_id=loan_id,
            actor_user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Loan not found",
        )
    return APIResponse(success=True, data=loan.model_dump(), message="Owner handover confirmed")


@router.post("/loans/{loan_id}/confirm-handover/borrower", response_model=APIResponse)
async def confirm_handover_borrower(
    loan_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        loan = service.confirm_handover_borrower(
            loan_id=loan_id,
            actor_user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Loan not found",
        )
    return APIResponse(success=True, data=loan.model_dump(), message="Borrower handover confirmed")


@router.post("/loans/{loan_id}/initiate-return", response_model=APIResponse)
async def initiate_return(
    loan_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        loan = service.initiate_return(
            loan_id=loan_id,
            actor_user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Loan not found",
        )
    return APIResponse(success=True, data=loan.model_dump(), message="Return initiated")


@router.post("/loans/{loan_id}/confirm-return/owner", response_model=APIResponse)
async def confirm_return_owner(
    loan_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        loan = service.confirm_return_owner(
            loan_id=loan_id,
            actor_user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Loan not found",
        )
    return APIResponse(success=True, data=loan.model_dump(), message="Return confirmed by owner")


@router.post("/loans/{loan_id}/cancel", response_model=APIResponse)
async def cancel_loan(
    loan_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        loan = service.cancel_loan(
            loan_id=loan_id,
            actor_user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Loan not found",
        )
    return APIResponse(success=True, data=loan.model_dump(), message="Loan cancelled")
