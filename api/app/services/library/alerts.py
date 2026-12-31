"""Alerts: in-app notifications, library mails, due reminders. Part of LibraryService (app/services/library_service.py), EM-087."""
from sqlalchemy import or_, and_
from typing import Optional
from datetime import datetime, timedelta
import logging
from app.services.bulk_email_service import BulkEmailService
from app.services.email_service import EmailService

from app.models.library import (
    Book,
    BookRequest,
    BookLoan,
    BookWishlistItem,
    BookNotification,
)
from app.models.user import User
from app.schemas.library import (
    LibraryNotificationResponse,
)
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache

logger = logging.getLogger(__name__)


class AlertMixin:
    def _create_notification(
        self,
        user_id: str,
        type_: str,
        payload: Optional[dict] = None,
        mark_sent: bool = True,
    ):
        notification = BookNotification(
            user_id=user_id,
            type=type_,
            payload_json=payload or {},
            sent_at=datetime.utcnow() if mark_sent else None,
        )
        self.db.add(notification)

    def _send_library_email(
        self,
        user_id: str,
        email_method: str,
        **kwargs,
    ):
        """
        Send transactional library email to a user if possible.
        Email failures are logged and do not break business flows.
        """
        try:
            user = self.db.query(User).filter(User.id == user_id).first()
            if not user or not user.email:
                return


            email_service = EmailService()
            method = getattr(email_service, email_method, None)
            if not method:
                logger.warning(f"Email method not found: {email_method}")
                return

            method(
                to_email=user.email,
                to_name=f"{user.first_name} {user.last_name}",
                **kwargs,
            )
        except Exception as e:
            logger.error(f"Failed to send library email via {email_method} to {user_id}: {str(e)}")

    def _send_library_emails(self, email_method: str, messages: list) -> None:
        """Send one library e-mail per (user_id, kwargs) in messages, in batches (EM-012)."""
        if not messages:
            return
        user_ids = {user_id for user_id, _ in messages}
        users = {
            str(user.id): user
            for user in self.db.query(User).filter(User.id.in_(user_ids)).all()
            if user.email
        }
        recipients = [(users[str(uid)], kwargs) for uid, kwargs in messages if str(uid) in users]
        BulkEmailService().send_to_each(
            email_method.removeprefix("send_").removesuffix("_email"),
            recipients,
            lambda mail, item: getattr(mail, email_method)(
                to_email=item[0].email,
                to_name=f"{item[0].first_name} {item[0].last_name}",
                **item[1],
            ),
        )

    def _notify_queue_offer(self, request: BookRequest):
        book = self.db.query(Book).filter(Book.id == request.book_id).first()
        payload = {
            "bookId": str(request.book_id),
            "requestId": str(request.id),
            "title": book.title if book else None,
            "offerExpiresAt": request.offer_expires_at.isoformat() if request.offer_expires_at else None,
        }
        self._create_notification(
            user_id=str(request.requester_id),
            type_="queue_offer",
            payload=payload,
        )
        self._send_library_email(
            user_id=str(request.requester_id),
            email_method="send_library_queue_offer_email",
            book_title=book.title if book else "Livre",
            offer_expires_at=request.offer_expires_at.isoformat() if request.offer_expires_at else None,
        )

    def _notify_owner_request_ready(self, book: Book, request: BookRequest):
        requester = self.db.query(User).filter(User.id == request.requester_id).first()
        requester_name = None
        if requester:
            requester_name = f"{requester.first_name} {requester.last_name}".strip()

        payload = {
            "bookId": str(book.id),
            "requestId": str(request.id),
            "requesterId": str(request.requester_id),
            "requesterName": requester_name,
            "title": book.title,
        }
        self._create_notification(
            user_id=str(book.owner_id),
            type_="owner_request_ready",
            payload=payload,
        )
        self._send_library_email(
            user_id=str(book.owner_id),
            email_method="send_library_owner_request_ready_email",
            book_title=book.title or "Livre",
            requester_name=requester_name,
        )

    def _notify_loan_created(self, loan: BookLoan, book: Optional[Book]):
        title = book.title if book and book.title else "Livre"
        due_at = loan.due_at.isoformat() if loan.due_at else None
        payload = {
            "loanId": str(loan.id),
            "bookId": str(loan.book_id),
            "title": title,
            "status": loan.status,
            "dueAt": due_at,
        }
        # Notify borrower
        self._create_notification(
            user_id=str(loan.borrower_id),
            type_="loan_created",
            payload=payload,
        )
        self._send_library_email(
            user_id=str(loan.borrower_id),
            email_method="send_library_loan_created_email",
            book_title=title,
            due_at=due_at,
            role="borrower",
        )
        # Notify owner
        self._create_notification(
            user_id=str(loan.owner_id),
            type_="loan_created",
            payload=payload,
        )
        self._send_library_email(
            user_id=str(loan.owner_id),
            email_method="send_library_loan_created_email",
            book_title=title,
            due_at=due_at,
            role="owner",
        )

    def _notify_wishlist_matches_for_book(self, book: Book):
        if not book.title:
            return
        match_clauses = [BookWishlistItem.title.ilike(f"%{book.title}%")]
        if book.author:
            match_clauses.append(
                and_(
                    BookWishlistItem.author.isnot(None),
                    BookWishlistItem.author.ilike(f"%{book.author}%"),
                )
            )
        matching_items = (
            self.db.query(BookWishlistItem)
            .filter(
                BookWishlistItem.is_active == True,
                BookWishlistItem.user_id != book.owner_id,
                or_(*match_clauses),
            )
            .all()
        )

        notified_users = set()
        emails = []
        for item in matching_items:
            if str(item.user_id) in notified_users:
                continue
            notified_users.add(str(item.user_id))
            payload = {
                "bookId": str(book.id),
                "wishlistItemId": str(item.id),
                "title": book.title,
                "author": book.author,
                "ownerId": str(book.owner_id),
            }
            self._create_notification(
                user_id=str(item.user_id),
                type_="wishlist_match",
                payload=payload,
            )
            emails.append((str(item.user_id), {"book_title": book.title, "book_author": book.author}))
        self._send_library_emails("send_library_wishlist_match_email", emails)

    def get_notifications(
        self,
        user_id: str,
        unread_only: bool = False,
        page: int = 1,
        limit: int = 20,
    ) -> PaginatedResponse[LibraryNotificationResponse]:
        cache_key = f"library_notifications_user:{user_id}_unread:{unread_only}_page:{page}_limit:{limit}"
        cached_data = list_cache.get(cache_key)
        if cached_data is not None:
            return cached_data

        query = self.db.query(BookNotification).filter(BookNotification.user_id == user_id)
        if unread_only:
            query = query.filter(BookNotification.read_at.is_(None))
        total = query.count()
        offset = (page - 1) * limit
        notifications = (
            query.order_by(BookNotification.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        result = PaginatedResponse(
            data=[self._notification_to_dict(n) for n in notifications],
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit,
        )
        list_cache.set(cache_key, result)
        return result

    def mark_notification_read(self, notification_id: str, user_id: str, actor_role: str) -> Optional[LibraryNotificationResponse]:
        notification = self.db.query(BookNotification).filter(BookNotification.id == notification_id).first()
        if not notification:
            return None
        is_admin = actor_role in ["admin", "super_admin"]
        if not is_admin and str(notification.user_id) != str(user_id):
            raise ValueError("Not authorized to update this notification")
        notification.read_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(notification)
        self._invalidate_cache()
        return self._notification_to_dict(notification)

    def send_due_reminders(self, days_before: int = 3) -> dict:
        if days_before < 0 or days_before > 30:
            raise ValueError("days_before must be between 0 and 30")

        now = datetime.utcnow()
        start = now
        end = now + timedelta(days=days_before)
        loans = (
            self.db.query(BookLoan)
            .filter(
                BookLoan.status == "active",
                BookLoan.due_at.isnot(None),
                BookLoan.due_at >= start,
                BookLoan.due_at <= end,
            )
            .all()
        )

        created = 0
        emails = []
        for loan in loans:
            borrower = self.db.query(User).filter(User.id == loan.borrower_id).first()
            book = self.db.query(Book).filter(Book.id == loan.book_id).first()
            payload = {
                "loanId": str(loan.id),
                "bookId": str(loan.book_id),
                "title": book.title if book else None,
                "dueAt": loan.due_at.isoformat() if loan.due_at else None,
            }
            self._create_notification(
                user_id=str(loan.borrower_id),
                type_="loan_due_reminder",
                payload=payload,
            )
            emails.append((
                str(loan.borrower_id),
                {
                    "book_title": book.title if book else "Livre",
                    "due_at": loan.due_at.isoformat() if loan.due_at else None,
                },
            ))
            created += 1
        self.db.commit()
        self._send_library_emails("send_library_loan_due_reminder_email", emails)
        self._invalidate_cache()
        return {"remindersCreated": created}
