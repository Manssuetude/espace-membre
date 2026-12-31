"""
Library between members (EM-022): books, waiting list, loans, wishlist and alerts.

Entry point kept for the callers (EM-087): the code is in app/services/library/, one
module per sub-domain, assembled here into LibraryService.
"""
from app.services.library.alerts import AlertMixin
from app.services.library.base import LibraryBase
from app.services.library.books import BookMixin
from app.services.library.loans import LoanMixin
from app.services.library.queue import QueueMixin
from app.services.library.wishlist import WishlistMixin

__all__ = ["LibraryService"]


class LibraryService(BookMixin, QueueMixin, LoanMixin, WishlistMixin, AlertMixin, LibraryBase):
    """Every library action of a member, on the tables of app/models/library.py."""
