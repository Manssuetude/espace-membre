"""Shared state, rules and converters of the library. Part of LibraryService (app/services/library_service.py), EM-087."""
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timezone
import logging

from app.models.library import (
    Book,
    BookRequest,
    BookLoan,
    BookWishlistItem,
    BookNotification,
)
from app.models.user import User
from app.schemas.library import (
    LibraryMemberSummary,
    BookResponse,
    BookRequestResponse,
    BookLoanResponse,
    WishlistItemResponse,
    LibraryNotificationResponse,
)
from app.core.cache import list_cache
from app.services.r2_storage_service import R2StorageService

logger = logging.getLogger(__name__)


class LibraryBase:
    def __init__(self, db: Session):
        self.db = db
        self.storage_service = R2StorageService()

    def _invalidate_cache(self):
        list_cache.invalidate_pattern("library_books_list")
        list_cache.invalidate_pattern("library_notifications")
        list_cache.invalidate_pattern("library_wishlist")

    def _calculate_default_loan_days(self, page_count: Optional[int]) -> int:
        if not page_count or page_count <= 0:
            return 21
        if page_count <= 200:
            return 14
        if page_count <= 400:
            return 21
        return 30

    def _max_concurrent_loans_per_borrower(self) -> int:
        return 2

    def _parse_datetime(self, value: str) -> datetime:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt

    def _is_available_now(self, book: Book) -> bool:
        if book.status != "available":
            return False
        if book.availability_mode == "paused":
            return False
        if book.availability_mode == "from_date":
            if not book.available_from:
                return False
            return book.available_from <= datetime.utcnow()
        return True

    def _request_to_dict(self, request: BookRequest) -> BookRequestResponse:
        requester = self.db.query(User).filter(User.id == request.requester_id).first()
        requester_summary = None
        if requester:
            requester_summary = LibraryMemberSummary(
                id=str(requester.id),
                firstName=requester.first_name,
                lastName=requester.last_name,
            )
        return BookRequestResponse(
            id=str(request.id),
            bookId=str(request.book_id),
            requesterId=str(request.requester_id),
            requester=requester_summary,
            status=request.status,
            queuePosition=request.queue_position,
            offeredAt=request.offered_at.isoformat() if request.offered_at else None,
            offerExpiresAt=request.offer_expires_at.isoformat() if request.offer_expires_at else None,
            acceptedAt=request.accepted_at.isoformat() if request.accepted_at else None,
            cancelledAt=request.cancelled_at.isoformat() if request.cancelled_at else None,
            createdAt=request.created_at.isoformat() if request.created_at else None,
            updatedAt=request.updated_at.isoformat() if request.updated_at else None,
        )

    def _loan_to_dict(self, loan: BookLoan) -> BookLoanResponse:
        owner = self.db.query(User).filter(User.id == loan.owner_id).first()
        borrower = self.db.query(User).filter(User.id == loan.borrower_id).first()
        owner_summary = None
        borrower_summary = None
        if owner:
            owner_summary = LibraryMemberSummary(
                id=str(owner.id),
                firstName=owner.first_name,
                lastName=owner.last_name,
            )
        if borrower:
            borrower_summary = LibraryMemberSummary(
                id=str(borrower.id),
                firstName=borrower.first_name,
                lastName=borrower.last_name,
            )
        return BookLoanResponse(
            id=str(loan.id),
            bookId=str(loan.book_id),
            ownerId=str(loan.owner_id),
            owner=owner_summary,
            borrowerId=str(loan.borrower_id),
            borrower=borrower_summary,
            sourceRequestId=str(loan.source_request_id) if loan.source_request_id else None,
            status=loan.status,
            plannedStartAt=loan.planned_start_at.isoformat() if loan.planned_start_at else None,
            startedAt=loan.started_at.isoformat() if loan.started_at else None,
            dueAt=loan.due_at.isoformat() if loan.due_at else None,
            returnedAt=loan.returned_at.isoformat() if loan.returned_at else None,
            ownerHandoverConfirmedAt=loan.owner_handover_confirmed_at.isoformat() if loan.owner_handover_confirmed_at else None,
            borrowerHandoverConfirmedAt=loan.borrower_handover_confirmed_at.isoformat() if loan.borrower_handover_confirmed_at else None,
            borrowerReturnConfirmedAt=loan.borrower_return_confirmed_at.isoformat() if loan.borrower_return_confirmed_at else None,
            ownerReturnConfirmedAt=loan.owner_return_confirmed_at.isoformat() if loan.owner_return_confirmed_at else None,
            createdAt=loan.created_at.isoformat() if loan.created_at else None,
            updatedAt=loan.updated_at.isoformat() if loan.updated_at else None,
        )

    def _wishlist_to_dict(self, item: BookWishlistItem) -> WishlistItemResponse:
        return WishlistItemResponse(
            id=str(item.id),
            userId=str(item.user_id),
            title=item.title,
            author=item.author,
            category=item.category,
            comment=item.comment,
            isActive=item.is_active,
            createdAt=item.created_at.isoformat() if item.created_at else None,
            updatedAt=item.updated_at.isoformat() if item.updated_at else None,
        )

    def _notification_to_dict(self, notification: BookNotification) -> LibraryNotificationResponse:
        return LibraryNotificationResponse(
            id=str(notification.id),
            userId=str(notification.user_id),
            type=notification.type,
            payload=notification.payload_json,
            sentAt=notification.sent_at.isoformat() if notification.sent_at else None,
            readAt=notification.read_at.isoformat() if notification.read_at else None,
            createdAt=notification.created_at.isoformat() if notification.created_at else None,
        )

    def _book_to_dict(self, book: Book, viewer_user_id: Optional[str] = None) -> BookResponse:
        signed_image_url = self.storage_service.generate_signed_url(book.image_url)
        owner = self.db.query(User).filter(User.id == book.owner_id).first()
        owner_summary = None
        if owner:
            owner_summary = LibraryMemberSummary(
                id=str(owner.id),
                firstName=owner.first_name,
                lastName=owner.last_name,
            )
        return BookResponse(
            id=str(book.id),
            ownerId=str(book.owner_id),
            owner=owner_summary,
            title=book.title,
            author=book.author,
            description=book.description,
            comment=book.comment,
            category=book.category,
            pageCount=book.page_count,
            language=book.language,
            condition=book.condition,
            imageUrl=signed_image_url,
            availabilityMode=book.availability_mode,
            availableFrom=book.available_from.isoformat() if book.available_from else None,
            status=book.status,
            defaultLoanDays=book.default_loan_days,
            isAvailableNow=self._is_available_now(book),
            hasMyActiveRequest=self._user_has_active_request_for_book(str(book.id), viewer_user_id),
            createdAt=book.created_at.isoformat() if book.created_at else None,
            updatedAt=book.updated_at.isoformat() if book.updated_at else None,
        )
