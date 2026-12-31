"""Routes of the books (EM-087), mounted by app/api/v1/library/__init__.py."""
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.library import (
    LibraryBookCategory,
    CreateBookRequest,
    UpdateBookRequest,
    UpdateBookAvailabilityRequest,
)
from app.schemas.common import APIResponse
from app.services.library_service import LibraryService
from app.services.r2_storage_service import R2StorageService
from app.api.v1.library.access import _ensure_library_member, _ensure_owner_or_admin

router = APIRouter()


@router.get("/books", response_model=APIResponse)
async def get_books(
    search: Optional[str] = Query(None, description="Search by title, author or description"),
    category: Optional[LibraryBookCategory] = Query(None, description="Filter by category"),
    status_filter: Optional[str] = Query("all", alias="status", description="Filter by status: all, available, reserved, loaned, paused"),
    availableOnly: bool = Query(False, description="Return only currently available books"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    result = service.get_books(
        search=search,
        category=category,
        status=status_filter,
        exclude_owner_id=str(current_user.id),
        viewer_user_id=str(current_user.id),
        available_only=availableOnly,
        page=page,
        limit=limit,
    )
    return APIResponse(success=True, data=result.model_dump())


@router.get("/books/mine", response_model=APIResponse)
async def get_my_books(
    search: Optional[str] = Query(None, description="Search by title, author or description"),
    category: Optional[LibraryBookCategory] = Query(None, description="Filter by category"),
    status_filter: Optional[str] = Query("all", alias="status", description="Filter by status: all, available, reserved, loaned, paused"),
    availableOnly: bool = Query(False, description="Return only currently available books"),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    result = service.get_books(
        search=search,
        category=category,
        status=status_filter,
        owner_id=str(current_user.id),
        viewer_user_id=str(current_user.id),
        available_only=availableOnly,
        page=page,
        limit=limit,
    )
    return APIResponse(success=True, data=result.model_dump())


@router.get("/books/{book_id}", response_model=APIResponse)
async def get_book(
    book_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    book = service.get_book_by_id(book_id, viewer_user_id=str(current_user.id))
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    return APIResponse(success=True, data=book.model_dump())


@router.post("/books", response_model=APIResponse)
async def create_book(
    title: str = Form(...),
    author: str = Form(...),
    description: Optional[str] = Form(None),
    comment: Optional[str] = Form(None),
    category: Optional[LibraryBookCategory] = Form(None),
    pageCount: Optional[int] = Form(None),
    language: Optional[str] = Form(None),
    condition: Optional[str] = Form(None),
    availabilityMode: str = Form("always"),
    availableFrom: Optional[str] = Form(None),
    defaultLoanDays: Optional[int] = Form(None),
    image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    storage_service = R2StorageService()

    image_url = None
    if image:
        try:
            image_url, _ = storage_service.upload_upload_file(
                image,
                folder="library",
                owner_id=str(current_user.id),
            )
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    data = CreateBookRequest(
        title=title,
        author=author,
        description=description,
        comment=comment,
        category=category,
        pageCount=pageCount,
        language=language,
        condition=condition,
        availabilityMode=availabilityMode,
        availableFrom=availableFrom,
        defaultLoanDays=defaultLoanDays,
    )

    try:
        book = service.create_book(data, str(current_user.id), image_url=image_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return APIResponse(
        success=True,
        data=book.model_dump(),
        message="Book listing created successfully",
    )


@router.patch("/books/{book_id}", response_model=APIResponse)
async def update_book(
    book_id: str,
    title: Optional[str] = Form(None),
    author: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    comment: Optional[str] = Form(None),
    category: Optional[LibraryBookCategory] = Form(None),
    pageCount: Optional[int] = Form(None),
    language: Optional[str] = Form(None),
    condition: Optional[str] = Form(None),
    availabilityMode: Optional[str] = Form(None),
    availableFrom: Optional[str] = Form(None),
    status_value: Optional[str] = Form(None, alias="status"),
    defaultLoanDays: Optional[int] = Form(None),
    image: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    existing = service.get_book_by_id(book_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    _ensure_owner_or_admin(current_user, existing.ownerId)

    storage_service = R2StorageService()
    image_url = None
    if image:
        try:
            image_url, _ = storage_service.upload_upload_file(
                image,
                folder="library",
                owner_id=str(current_user.id),
            )
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    data = UpdateBookRequest(
        title=title,
        author=author,
        description=description,
        comment=comment,
        category=category,
        pageCount=pageCount,
        language=language,
        condition=condition,
        availabilityMode=availabilityMode,
        availableFrom=availableFrom,
        status=status_value,
        defaultLoanDays=defaultLoanDays,
    )

    try:
        book = service.update_book(book_id, data, image_url=image_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )

    return APIResponse(
        success=True,
        data=book.model_dump(),
        message="Book listing updated successfully",
    )


@router.patch("/books/{book_id}/availability", response_model=APIResponse)
async def update_book_availability(
    book_id: str,
    data: UpdateBookAvailabilityRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    existing = service.get_book_by_id(book_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    _ensure_owner_or_admin(current_user, existing.ownerId)

    book = service.update_book_availability(book_id, data)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )

    return APIResponse(
        success=True,
        data=book.model_dump(),
        message="Book availability updated successfully",
    )


@router.delete("/books/{book_id}", response_model=APIResponse)
async def delete_book(
    book_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    _ensure_library_member(current_user)
    service = LibraryService(db)
    existing = service.get_book_by_id(book_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    _ensure_owner_or_admin(current_user, existing.ownerId)

    success = service.delete_book(book_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )

    return APIResponse(success=True, message="Book listing deleted successfully")
