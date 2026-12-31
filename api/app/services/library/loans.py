"""Loans: creation, handover, return, cancellation. Part of LibraryService (app/services/library_service.py), EM-087."""
from sqlalchemy import or_
from typing import Optional
from datetime import datetime, timedelta
import logging

from app.models.library import (
    Book,
    BookRequest,
    BookLoan,
)
from app.schemas.library import (
    CreateLoanRequest,
    BookLoanResponse,
)
from app.schemas.common import PaginatedResponse

logger = logging.getLogger(__name__)


class LoanMixin:
    def _resolve_loan_duration_days(self, loan: BookLoan, book: Optional[Book] = None) -> int:
        # Keep user-selected duration (dueDays) when available by deriving from initial schedule.
        if loan.due_at and loan.planned_start_at:
            delta_days = int(round((loan.due_at - loan.planned_start_at).total_seconds() / 86400))
            if delta_days > 0:
                return delta_days
        if loan.due_at and loan.created_at:
            delta_days = int(round((loan.due_at - loan.created_at).total_seconds() / 86400))
            if delta_days > 0:
                return delta_days
        if book and book.default_loan_days:
            return book.default_loan_days
        if book:
            return self._calculate_default_loan_days(book.page_count)
        return 21

    def _activate_loan(self, loan: BookLoan, book: Optional[Book], started_at: datetime):
        loan.status = "active"
        loan.started_at = started_at
        duration_days = self._resolve_loan_duration_days(loan, book)
        loan.due_at = started_at + timedelta(days=duration_days)
        if book:
            book.status = "loaned"

    def _book_has_open_loan(self, book_id: str) -> bool:
        open_statuses = ["pending_handover", "active", "pending_return"]
        return (
            self.db.query(BookLoan)
            .filter(BookLoan.book_id == book_id, BookLoan.status.in_(open_statuses))
            .first()
            is not None
        )

    def _borrower_open_loan_count(self, borrower_id: str) -> int:
        open_statuses = ["pending_handover", "active", "pending_return"]
        return (
            self.db.query(BookLoan)
            .filter(
                BookLoan.borrower_id == borrower_id,
                BookLoan.status.in_(open_statuses),
            )
            .count()
        )

    def _loan_schedule(self, book: Book, payload: Optional[CreateLoanRequest]):
        """Loan length in days and planned start, from the request or the book."""
        due_days = book.default_loan_days or self._calculate_default_loan_days(book.page_count)
        if payload and payload.dueDays is not None:
            if payload.dueDays < 1 or payload.dueDays > 120:
                raise ValueError("dueDays must be between 1 and 120")
            due_days = payload.dueDays
        planned_start_at = None
        if payload and payload.plannedStartAt:
            planned_start_at = self._parse_datetime(payload.plannedStartAt)
        return due_days, planned_start_at

    def create_loan_from_request(
        self,
        request_id: str,
        actor_user_id: str,
        actor_role: str,
        payload: Optional[CreateLoanRequest] = None,
    ) -> Optional[BookLoanResponse]:
        request = self.db.query(BookRequest).filter(BookRequest.id == request_id).first()
        if not request:
            return None

        if request.status != "accepted":
            raise ValueError("Loan can only be created from an accepted request")

        book = self.db.query(Book).filter(Book.id == request.book_id).first()
        if not book:
            raise ValueError("Book not found")

        if str(book.owner_id) != str(actor_user_id):
            raise ValueError("Only the owner can create a loan from a request")

        if self._book_has_open_loan(str(book.id)):
            raise ValueError("This book already has an open loan")

        borrower_open_loans = self._borrower_open_loan_count(str(request.requester_id))
        max_concurrent_loans = self._max_concurrent_loans_per_borrower()
        if borrower_open_loans >= max_concurrent_loans:
            raise ValueError(
                f"Borrower has reached the maximum number of concurrent loans ({max_concurrent_loans})"
            )

        due_days, planned_start_at = self._loan_schedule(book, payload)
        now = datetime.utcnow()
        loan = BookLoan(
            book_id=book.id,
            owner_id=book.owner_id,
            borrower_id=request.requester_id,
            source_request_id=request.id,
            status="pending_handover",
            planned_start_at=planned_start_at,
            due_at=(planned_start_at or now) + timedelta(days=due_days),
        )
        request.status = "fulfilled"
        request.updated_at = now
        book.status = "reserved"
        self.db.add(loan)
        self.db.commit()
        self.db.refresh(loan)
        self._notify_loan_created(loan, book)
        self.db.commit()
        self._invalidate_cache()
        return self._loan_to_dict(loan)

    def get_loan_by_id(self, loan_id: str) -> Optional[BookLoanResponse]:
        loan = self.db.query(BookLoan).filter(BookLoan.id == loan_id).first()
        if not loan:
            return None
        return self._loan_to_dict(loan)

    def get_my_loans(
        self,
        user_id: str,
        role: str,
        status: Optional[str] = "all",
        page: int = 1,
        limit: int = 10,
    ) -> PaginatedResponse[BookLoanResponse]:
        query = self.db.query(BookLoan)
        if role not in ["admin", "super_admin"]:
            query = query.filter(
                or_(
                    BookLoan.owner_id == user_id,
                    BookLoan.borrower_id == user_id,
                )
            )
        if status and status != "all":
            query = query.filter(BookLoan.status == status)

        total = query.count()
        offset = (page - 1) * limit
        loans = (
            query.order_by(BookLoan.created_at.desc()).offset(offset).limit(limit).all()
        )
        return PaginatedResponse(
            data=[self._loan_to_dict(loan) for loan in loans],
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit,
        )

    def confirm_handover_owner(self, loan_id: str, actor_user_id: str, actor_role: str) -> Optional[BookLoanResponse]:
        loan = self.db.query(BookLoan).filter(BookLoan.id == loan_id).first()
        if not loan:
            return None
        is_admin = actor_role in ["admin", "super_admin"]
        if not is_admin and str(loan.owner_id) != str(actor_user_id):
            raise ValueError("Only owner can confirm owner handover")
        if loan.status != "pending_handover":
            raise ValueError("Loan is not awaiting handover confirmation")

        now = datetime.utcnow()
        loan.owner_handover_confirmed_at = now
        loan.updated_at = now
        if loan.borrower_handover_confirmed_at:
            book = self.db.query(Book).filter(Book.id == loan.book_id).first()
            self._activate_loan(loan, book, now)
        self.db.commit()
        self.db.refresh(loan)
        self._invalidate_cache()
        return self._loan_to_dict(loan)

    def confirm_handover_borrower(self, loan_id: str, actor_user_id: str, actor_role: str) -> Optional[BookLoanResponse]:
        loan = self.db.query(BookLoan).filter(BookLoan.id == loan_id).first()
        if not loan:
            return None
        is_admin = actor_role in ["admin", "super_admin"]
        if not is_admin and str(loan.borrower_id) != str(actor_user_id):
            raise ValueError("Only borrower can confirm borrower handover")
        if loan.status != "pending_handover":
            raise ValueError("Loan is not awaiting handover confirmation")

        now = datetime.utcnow()
        loan.borrower_handover_confirmed_at = now
        loan.updated_at = now
        if loan.owner_handover_confirmed_at:
            book = self.db.query(Book).filter(Book.id == loan.book_id).first()
            self._activate_loan(loan, book, now)
        self.db.commit()
        self.db.refresh(loan)
        self._invalidate_cache()
        return self._loan_to_dict(loan)

    def initiate_return(self, loan_id: str, actor_user_id: str, actor_role: str) -> Optional[BookLoanResponse]:
        loan = self.db.query(BookLoan).filter(BookLoan.id == loan_id).first()
        if not loan:
            return None
        is_admin = actor_role in ["admin", "super_admin"]
        if not is_admin and str(loan.borrower_id) != str(actor_user_id):
            raise ValueError("Only borrower can initiate return")
        if loan.status != "active":
            raise ValueError("Only active loans can initiate return")

        now = datetime.utcnow()
        loan.status = "pending_return"
        loan.borrower_return_confirmed_at = now
        loan.updated_at = now
        self.db.commit()
        self.db.refresh(loan)
        self._invalidate_cache()
        return self._loan_to_dict(loan)

    def confirm_return_owner(self, loan_id: str, actor_user_id: str, actor_role: str) -> Optional[BookLoanResponse]:
        loan = self.db.query(BookLoan).filter(BookLoan.id == loan_id).first()
        if not loan:
            return None
        is_admin = actor_role in ["admin", "super_admin"]
        if not is_admin and str(loan.owner_id) != str(actor_user_id):
            raise ValueError("Only owner can confirm return")
        if loan.status != "pending_return":
            raise ValueError("Loan is not awaiting return confirmation")

        now = datetime.utcnow()
        loan.owner_return_confirmed_at = now
        loan.returned_at = now
        loan.status = "completed"
        loan.updated_at = now

        book = self.db.query(Book).filter(Book.id == loan.book_id).first()
        if book:
            self._promote_next_and_update_book_status(book)

        self.db.commit()
        self.db.refresh(loan)
        self._invalidate_cache()
        return self._loan_to_dict(loan)

    def cancel_loan(self, loan_id: str, actor_user_id: str, actor_role: str) -> Optional[BookLoanResponse]:
        loan = self.db.query(BookLoan).filter(BookLoan.id == loan_id).first()
        if not loan:
            return None
        is_admin = actor_role in ["admin", "super_admin"]
        is_owner = str(loan.owner_id) == str(actor_user_id)
        if not (is_admin or is_owner):
            raise ValueError("Only owner or admin can cancel loan")
        if loan.status in ["completed", "cancelled"]:
            raise ValueError("Loan is already closed")

        now = datetime.utcnow()
        loan.status = "cancelled"
        loan.updated_at = now

        book = self.db.query(Book).filter(Book.id == loan.book_id).first()
        if book:
            self._promote_next_and_update_book_status(book)

        self.db.commit()
        self.db.refresh(loan)
        self._invalidate_cache()
        return self._loan_to_dict(loan)
