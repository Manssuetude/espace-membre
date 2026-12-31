"""Routes of the waiting list (book requests) (EM-087), mounted by app/api/v1/library/__init__.py."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.library import (
    CreateLoanRequest,
)
from app.schemas.common import APIResponse
from app.services.library_service import LibraryService
from app.models.library import BookRequest, Book
from app.api.v1.library.access import _ensure_library_member

router = APIRouter()


@router.post("/books/{book_id}/request", response_model=APIResponse)
async def request_book(
    book_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        request = service.create_request(book_id, str(current_user.id))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return APIResponse(
        success=True,
        data=request.model_dump(),
        message="Book request created successfully",
    )


@router.get("/books/{book_id}/requests", response_model=APIResponse)
async def get_book_requests(
    book_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    book = service.get_book_by_id(book_id)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    if str(current_user.id) != str(book.ownerId):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner can access requests for this book",
        )
    requests = service.get_book_requests(book_id)
    return APIResponse(success=True, data=[req.model_dump() for req in requests])


@router.post("/requests/{request_id}/cancel", response_model=APIResponse)
async def cancel_request(
    request_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    try:
        request = service.cancel_request(
            request_id=request_id,
            actor_user_id=str(current_user.id),
            actor_role=current_user.role,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if not request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Request not found",
        )

    return APIResponse(
        success=True,
        data=request.model_dump(),
        message="Book request cancelled successfully",
    )


@router.post("/requests/{request_id}/expire", response_model=APIResponse)
async def expire_request(
    request_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if current_user.role not in ["admin", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    service = LibraryService(db)
    try:
        request = service.expire_request(request_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if not request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Request not found",
        )

    return APIResponse(
        success=True,
        data=request.model_dump(),
        message="Book request expired successfully",
    )


@router.post("/requests/{request_id}/create-loan", response_model=APIResponse)
async def create_loan_from_request(
    request_id: str,
    data: CreateLoanRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    # Defense-in-depth auth check at route layer.
    request_model = db.query(BookRequest).filter(BookRequest.id == request_id).first()
    if not request_model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Request not found",
        )
    book_model = db.query(Book).filter(Book.id == request_model.book_id).first()
    if not book_model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    if str(current_user.id) != str(book_model.owner_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner can create a loan from a request",
        )

    service = LibraryService(db)
    try:
        loan = service.create_loan_from_request(
            request_id=request_id,
            actor_user_id=str(current_user.id),
            actor_role=current_user.role,
            payload=data,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Request not found",
        )

    return APIResponse(
        success=True,
        data=loan.model_dump(),
        message="Loan created successfully",
    )
