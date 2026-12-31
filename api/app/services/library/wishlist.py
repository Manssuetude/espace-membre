"""Wishlist of the member. Part of LibraryService (app/services/library_service.py), EM-087."""
from typing import Optional
from datetime import datetime
import logging

from app.models.library import (
    BookWishlistItem,
)
from app.schemas.library import (
    CreateWishlistItemRequest,
    UpdateWishlistItemRequest,
    WishlistItemResponse,
)

logger = logging.getLogger(__name__)


class WishlistMixin:
    def create_wishlist_item(
        self, user_id: str, data: CreateWishlistItemRequest
    ) -> WishlistItemResponse:
        item = BookWishlistItem(
            user_id=user_id,
            title=data.title,
            author=data.author,
            category=data.category,
            comment=data.comment,
            is_active=True,
        )
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        self._invalidate_cache()
        return self._wishlist_to_dict(item)

    def get_my_wishlist(self, user_id: str, active_only: bool = False) -> list[WishlistItemResponse]:
        query = self.db.query(BookWishlistItem).filter(BookWishlistItem.user_id == user_id)
        if active_only:
            query = query.filter(BookWishlistItem.is_active == True)
        items = query.order_by(BookWishlistItem.created_at.desc()).all()
        return [self._wishlist_to_dict(item) for item in items]

    def update_wishlist_item(
        self,
        item_id: str,
        user_id: str,
        data: UpdateWishlistItemRequest,
        actor_role: str,
    ) -> Optional[WishlistItemResponse]:
        item = self.db.query(BookWishlistItem).filter(BookWishlistItem.id == item_id).first()
        if not item:
            return None
        is_admin = actor_role in ["admin", "super_admin"]
        if not is_admin and str(item.user_id) != str(user_id):
            raise ValueError("Not authorized to update this wishlist item")

        if data.title is not None:
            item.title = data.title
        if data.author is not None:
            item.author = data.author
        if data.category is not None:
            item.category = data.category
        if data.comment is not None:
            item.comment = data.comment
        if data.isActive is not None:
            item.is_active = data.isActive
        item.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(item)
        self._invalidate_cache()
        return self._wishlist_to_dict(item)

    def delete_wishlist_item(self, item_id: str, user_id: str, actor_role: str) -> bool:
        item = self.db.query(BookWishlistItem).filter(BookWishlistItem.id == item_id).first()
        if not item:
            return False
        is_admin = actor_role in ["admin", "super_admin"]
        if not is_admin and str(item.user_id) != str(user_id):
            raise ValueError("Not authorized to delete this wishlist item")
        self.db.delete(item)
        self.db.commit()
        self._invalidate_cache()
        return True
