"""Waiting list: requests, queue positions, offers. Part of LibraryService (app/services/library_service.py), EM-087."""
from sqlalchemy import func
from typing import Optional
from datetime import datetime
import logging

from app.models.library import (
    Book,
    BookRequest,
)
from app.schemas.library import (
    BookRequestResponse,
)

logger = logging.getLogger(__name__)


class QueueMixin:
    def _promote_next_and_update_book_status(self, book: Book):
        self._resequence_queue(str(book.id))
        if self._has_active_offer_or_accept(str(book.id)):
            book.status = "reserved"
            return

        promoted = self._promote_next_request(str(book.id))
        if promoted:
            book.status = "reserved"
        else:
            if book.availability_mode == "paused":
                book.status = "paused"
            else:
                book.status = "available"

    def _active_request_exists(self, book_id: str, requester_id: str) -> bool:
        active_statuses = ["queued", "offered", "accepted"]
        request = (
            self.db.query(BookRequest)
            .filter(
                BookRequest.book_id == book_id,
                BookRequest.requester_id == requester_id,
                BookRequest.status.in_(active_statuses),
            )
            .first()
        )
        return request is not None

    def _user_has_active_request_for_book(self, book_id: str, user_id: Optional[str]) -> bool:
        if not user_id:
            return False
        active_statuses = ["queued", "offered", "accepted"]
        return (
            self.db.query(BookRequest)
            .filter(
                BookRequest.book_id == book_id,
                BookRequest.requester_id == user_id,
                BookRequest.status.in_(active_statuses),
            )
            .first()
            is not None
        )

    def _has_active_offer_or_accept(
        self, book_id: str, exclude_request_id: Optional[str] = None
    ) -> bool:
        query = self.db.query(BookRequest).filter(
            BookRequest.book_id == book_id,
            BookRequest.status.in_(["offered", "accepted"]),
        )
        if exclude_request_id:
            query = query.filter(BookRequest.id != exclude_request_id)
        request = query.first()
        return request is not None

    def _next_queue_position(self, book_id: str) -> int:
        max_position = (
            self.db.query(func.max(BookRequest.queue_position))
            .filter(
                BookRequest.book_id == book_id,
                BookRequest.status == "queued",
            )
            .scalar()
        )
        return (max_position or 0) + 1

    def _resequence_queue(self, book_id: str):
        queued = (
            self.db.query(BookRequest)
            .filter(BookRequest.book_id == book_id, BookRequest.status == "queued")
            .order_by(BookRequest.created_at.asc())
            .all()
        )
        for idx, req in enumerate(queued, start=1):
            req.queue_position = idx

    def _promote_next_request(self, book_id: str) -> Optional[BookRequest]:
        """
        Promote earliest queued request to accepted.
        Returns promoted request, if any.
        """
        next_req = (
            self.db.query(BookRequest)
            .filter(BookRequest.book_id == book_id, BookRequest.status == "queued")
            .order_by(BookRequest.queue_position.asc(), BookRequest.created_at.asc())
            .first()
        )
        if not next_req:
            return None

        now = datetime.utcnow()
        next_req.status = "accepted"
        next_req.accepted_at = now
        next_req.offered_at = None
        next_req.offer_expires_at = None
        next_req.queue_position = None
        next_req.updated_at = now
        book = self.db.query(Book).filter(Book.id == book_id).first()
        if book:
            self._notify_owner_request_ready(book, next_req)
        # Availability alert (EM-022): the first of the waiting list learns that the book
        # is now for them (notification in the app and mail).
        self._notify_queue_offer(next_req)
        return next_req

    def _expire_overdue_offers(self, book_id: str):
        now = datetime.utcnow()
        overdue_offers = (
            self.db.query(BookRequest)
            .filter(
                BookRequest.book_id == book_id,
                BookRequest.status == "offered",
                BookRequest.offer_expires_at.isnot(None),
                BookRequest.offer_expires_at < now,
            )
            .all()
        )
        expired_any = False
        for req in overdue_offers:
            req.status = "expired"
            req.updated_at = now
            expired_any = True

        if expired_any:
            self._resequence_queue(book_id)
            # If no accepted request, offer to next in queue.
            if not self._has_active_offer_or_accept(book_id):
                promoted = self._promote_next_request(book_id)
                book = self.db.query(Book).filter(Book.id == book_id).first()
                if book:
                    if promoted:
                        book.status = "reserved"
                    elif book.status in ["reserved"]:
                        book.status = "available"
            self.db.commit()
            self._invalidate_cache()

    def create_request(self, book_id: str, requester_id: str) -> BookRequestResponse:
        book = self.db.query(Book).filter(Book.id == book_id).first()
        if not book:
            raise ValueError("Book not found")

        if str(book.owner_id) == str(requester_id):
            raise ValueError("Owner cannot request their own book")

        self._expire_overdue_offers(book_id)

        if self._active_request_exists(book_id, requester_id):
            raise ValueError("You already have an active request for this book")

        now = datetime.utcnow()
        request = BookRequest(
            book_id=book_id,
            requester_id=requester_id,
            status="queued",
            queue_position=self._next_queue_position(book_id),
        )

        can_offer_now = (
            book.status == "available"
            and self._is_available_now(book)
            and not self._has_active_offer_or_accept(book_id)
        )
        if can_offer_now:
            request.status = "accepted"
            request.queue_position = None
            request.accepted_at = now
            request.offered_at = None
            request.offer_expires_at = None
            book.status = "reserved"

        self.db.add(request)
        self.db.commit()
        self.db.refresh(request)
        if request.status == "accepted":
            self._notify_owner_request_ready(book, request)
            self.db.commit()
        self._invalidate_cache()
        return self._request_to_dict(request)

    def get_book_requests(self, book_id: str) -> list[BookRequestResponse]:
        self._expire_overdue_offers(book_id)
        requests = (
            self.db.query(BookRequest)
            .filter(BookRequest.book_id == book_id)
            .order_by(
                BookRequest.created_at.asc(),
            )
            .all()
        )
        return [self._request_to_dict(req) for req in requests]

    def cancel_request(self, request_id: str, actor_user_id: str, actor_role: str) -> Optional[BookRequestResponse]:
        request = self.db.query(BookRequest).filter(BookRequest.id == request_id).first()
        if not request:
            return None

        book = self.db.query(Book).filter(Book.id == request.book_id).first()
        if not book:
            return None

        is_admin = actor_role in ["admin", "super_admin"]
        is_requester = str(request.requester_id) == str(actor_user_id)
        is_owner = str(book.owner_id) == str(actor_user_id)
        if not (is_admin or is_requester or is_owner):
            raise ValueError("Not authorized to cancel this request")

        if request.status in ["cancelled", "expired", "fulfilled"]:
            raise ValueError("Request is already closed")

        now = datetime.utcnow()
        was_blocking = request.status in ["offered", "accepted"]
        request.status = "cancelled"
        request.cancelled_at = now
        request.updated_at = now

        self._resequence_queue(str(book.id))
        if was_blocking and not self._has_active_offer_or_accept(
            str(book.id), exclude_request_id=str(request.id)
        ):
            promoted = self._promote_next_request(str(book.id))
            if promoted:
                book.status = "reserved"
            elif book.status == "reserved":
                book.status = "available"

        self.db.commit()
        self.db.refresh(request)
        self._invalidate_cache()
        return self._request_to_dict(request)

    def expire_request(self, request_id: str) -> Optional[BookRequestResponse]:
        request = self.db.query(BookRequest).filter(BookRequest.id == request_id).first()
        if not request:
            return None

        if request.status != "offered":
            raise ValueError("Only offered requests can be expired")

        now = datetime.utcnow()
        request.status = "expired"
        request.updated_at = now

        book = self.db.query(Book).filter(Book.id == request.book_id).first()
        self._resequence_queue(str(request.book_id))
        promoted = None
        if not self._has_active_offer_or_accept(
            str(request.book_id), exclude_request_id=str(request.id)
        ):
            promoted = self._promote_next_request(str(request.book_id))
        if book:
            if promoted:
                book.status = "reserved"
            elif book.status == "reserved":
                book.status = "available"

        self.db.commit()
        self.db.refresh(request)
        self._invalidate_cache()
        return self._request_to_dict(request)
