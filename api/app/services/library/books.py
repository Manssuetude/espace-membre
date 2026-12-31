"""Books: list, detail, proposal, update, availability, deletion. Part of LibraryService (app/services/library_service.py), EM-087."""
from sqlalchemy import or_
from typing import Optional
from datetime import datetime, timezone
import logging

from app.models.library import (
    Book,
)
from app.schemas.library import (
    CreateBookRequest,
    UpdateBookRequest,
    UpdateBookAvailabilityRequest,
    BookResponse,
)
from app.schemas.common import PaginatedResponse
from app.core.cache import list_cache

logger = logging.getLogger(__name__)


class BookMixin:
    @staticmethod
    def _filtered_books(query, search, category, status, owner_id, exclude_owner_id, available_only):
        if search:
            search_term = f"%{search.lower()}%"
            query = query.filter(
                or_(
                    Book.title.ilike(search_term),
                    Book.author.ilike(search_term),
                    Book.description.ilike(search_term),
                    Book.category.ilike(search_term),
                )
            )

        if category:
            query = query.filter(Book.category == category)

        if status and status != "all":
            query = query.filter(Book.status == status)

        if owner_id:
            query = query.filter(Book.owner_id == owner_id)
        if exclude_owner_id:
            query = query.filter(Book.owner_id != exclude_owner_id)

        if available_only:
            now = datetime.utcnow()
            query = query.filter(
                Book.status == "available",
                Book.availability_mode != "paused",
                or_(
                    Book.availability_mode != "from_date",
                    Book.available_from <= now,
                ),
            )

        return query

    def get_books(
        self,
        search: Optional[str] = None,
        category: Optional[str] = None,
        status: Optional[str] = "all",
        owner_id: Optional[str] = None,
        exclude_owner_id: Optional[str] = None,
        viewer_user_id: Optional[str] = None,
        available_only: bool = False,
        page: int = 1,
        limit: int = 10,
    ) -> PaginatedResponse[BookResponse]:
        cache_key = (
            f"library_books_list_search:{search or ''}_category:{category or ''}"
            f"_status:{status or 'all'}_owner:{owner_id or ''}_exclude_owner:{exclude_owner_id or ''}"
            f"_viewer:{viewer_user_id or ''}"
            f"_available:{available_only}"
            f"_page:{page}_limit:{limit}"
        )
        cached_data = list_cache.get(cache_key)
        if cached_data is not None:
            return cached_data

        query = self._filtered_books(
            self.db.query(Book), search, category, status, owner_id, exclude_owner_id, available_only
        )

        total = query.count()
        offset = (page - 1) * limit
        books = (
            query.order_by(Book.created_at.desc()).offset(offset).limit(limit).all()
        )

        data = [self._book_to_dict(book, viewer_user_id=viewer_user_id) for book in books]

        result = PaginatedResponse(
            data=data,
            total=total,
            page=page,
            limit=limit,
            totalPages=(total + limit - 1) // limit,
        )
        list_cache.set(cache_key, result)
        return result

    def get_book_by_id(self, book_id: str, viewer_user_id: Optional[str] = None) -> Optional[BookResponse]:
        self._expire_overdue_offers(book_id)
        book = self.db.query(Book).filter(Book.id == book_id).first()
        if not book:
            return None
        return self._book_to_dict(book, viewer_user_id=viewer_user_id)

    def create_book(
        self,
        data: CreateBookRequest,
        owner_id: str,
        image_url: Optional[str] = None,
    ) -> BookResponse:
        if data.pageCount is not None and data.pageCount <= 0:
            raise ValueError("pageCount must be a positive integer")

        availability_mode = data.availabilityMode
        status = "paused" if availability_mode == "paused" else "available"
        default_loan_days = (
            data.defaultLoanDays
            if data.defaultLoanDays is not None
            else self._calculate_default_loan_days(data.pageCount)
        )

        if default_loan_days < 7 or default_loan_days > 90:
            raise ValueError("defaultLoanDays must be between 7 and 90")

        available_from_dt = None
        if data.availableFrom:
            available_from_dt = self._parse_datetime(data.availableFrom)

        book = Book(
            owner_id=owner_id,
            title=data.title,
            author=data.author,
            description=data.description,
            comment=data.comment,
            category=data.category,
            page_count=data.pageCount,
            language=data.language,
            condition=data.condition,
            image_url=image_url,
            availability_mode=availability_mode,
            available_from=available_from_dt,
            status=status,
            default_loan_days=default_loan_days,
        )
        self.db.add(book)
        self.db.commit()
        self.db.refresh(book)
        self._notify_wishlist_matches_for_book(book)
        self.db.commit()
        self._invalidate_cache()
        return self._book_to_dict(book)

    def update_book(
        self,
        book_id: str,
        data: UpdateBookRequest,
        image_url: Optional[str] = None,
    ) -> Optional[BookResponse]:
        book = self.db.query(Book).filter(Book.id == book_id).first()
        if not book:
            return None

        if data.pageCount is not None and data.pageCount <= 0:
            raise ValueError("pageCount must be a positive integer")

        if data.defaultLoanDays is not None:
            if data.defaultLoanDays < 7 or data.defaultLoanDays > 90:
                raise ValueError("defaultLoanDays must be between 7 and 90")

        if data.title is not None:
            book.title = data.title
        if data.author is not None:
            book.author = data.author
        if data.description is not None:
            book.description = data.description
        if data.comment is not None:
            book.comment = data.comment
        if data.category is not None:
            book.category = data.category
        if data.pageCount is not None:
            book.page_count = data.pageCount
        if data.language is not None:
            book.language = data.language
        if data.condition is not None:
            book.condition = data.condition
        if data.availabilityMode is not None:
            book.availability_mode = data.availabilityMode
        if data.availableFrom is not None:
            book.available_from = self._parse_datetime(data.availableFrom)
        if data.status is not None:
            book.status = data.status
        if data.defaultLoanDays is not None:
            book.default_loan_days = data.defaultLoanDays
        if image_url is not None:
            book.image_url = image_url

        if data.availabilityMode == "paused":
            book.status = "paused"
        elif data.availabilityMode in ["always", "from_date"] and book.status == "paused":
            book.status = "available"

        book.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(book)
        self._notify_wishlist_matches_for_book(book)
        self.db.commit()
        self._invalidate_cache()
        return self._book_to_dict(book)

    def update_book_availability(
        self,
        book_id: str,
        data: UpdateBookAvailabilityRequest,
    ) -> Optional[BookResponse]:
        book = self.db.query(Book).filter(Book.id == book_id).first()
        if not book:
            return None

        if data.availabilityMode is not None:
            book.availability_mode = data.availabilityMode

        if data.availableFrom is not None:
            book.available_from = self._parse_datetime(data.availableFrom)

        if data.status is not None:
            book.status = data.status

        if book.availability_mode == "paused":
            book.status = "paused"
        elif book.status == "paused":
            book.status = "available"

        book.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(book)
        self._invalidate_cache()
        return self._book_to_dict(book)

    def delete_book(self, book_id: str) -> bool:
        book = self.db.query(Book).filter(Book.id == book_id).first()
        if not book:
            return False
        self.db.delete(book)
        self.db.commit()
        self._invalidate_cache()
        return True
