"""News feed: publications by the Bureau, the commission leaders and admins, read by every member.

Publishing announces the post through the notification center, so each member's choices are honoured."""
from datetime import datetime
from typing import Optional

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.permissions import ADMIN_ROLES, BUREAU, in_commission, leads_an_active_commission
from app.models.news_post import NewsPost
from app.models.user import User
from app.services.bulk_email import dispatch_bulk
from app.services.email_service import ResendEmailService
from app.services.notification_service import announce_to_members

EXCERPT_LENGTH = 300


class NewsService:
    class NotAllowed(Exception):
        """Not the author and not an admin."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def can_publish(db: Session, user: User) -> bool:
        return user.role in ADMIN_ROLES or leads_an_active_commission(db, user) or in_commission(db, user, (BUREAU,))

    # --- reading ---------------------------------------------------------------------------------------------

    def list_posts(self, page: int, limit: int) -> dict:
        query = self.db.query(NewsPost)
        total = query.count()
        rows = query.order_by(NewsPost.created_at.desc(), NewsPost.id).offset((page - 1) * limit).limit(limit).all()
        return {
            "data": [self._to_dict(p) for p in rows],
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": (total + limit - 1) // limit,
        }

    # --- writing ---------------------------------------------------------------------------------------------

    def publish(
        self, author: User, title: str, body: str, background_tasks: Optional[BackgroundTasks] = None
    ) -> dict:
        post = NewsPost(
            author_id=author.id,
            author_name=f"{author.first_name} {author.last_name}".strip(),
            title=title,
            body=body,
        )
        self.db.add(post)
        self.db.commit()
        self.db.refresh(post)

        excerpt = body if len(body) <= EXCERPT_LENGTH else body[: EXCERPT_LENGTH - 1].rstrip() + "…"
        recipients = announce_to_members(self.db, "news_post", title, excerpt, link=f"/news/{post.id}")
        dispatch_bulk(
            background_tasks,
            ResendEmailService().send_notification_email,
            recipients,
            subject=title,
            title=title,
            message=excerpt,
            action_text="Lire l'actualité",
            action_url=f"{settings.FRONTEND_BASE_URL.rstrip('/')}/news/{post.id}",
            tags=["news", "notification"],
        )
        return self._to_dict(post)

    def update(self, post_id: str, user: User, title: Optional[str], body: Optional[str]) -> Optional[dict]:
        post = self._get(post_id)
        if post is None:
            return None
        self._check_owner(post, user)
        if title is not None:
            post.title = title
        if body is not None:
            post.body = body
        post.updated_at = datetime.utcnow()
        self.db.commit()
        return self._to_dict(post)

    def delete(self, post_id: str, user: User) -> bool:
        post = self._get(post_id)
        if post is None:
            return False
        self._check_owner(post, user)
        self.db.delete(post)
        self.db.commit()
        return True

    # --- helpers -----------------------------------------------------------------------------------------------

    def _get(self, post_id: str) -> Optional[NewsPost]:
        return self.db.query(NewsPost).filter(NewsPost.id == post_id).first()

    @staticmethod
    def _check_owner(post: NewsPost, user: User) -> None:
        if user.role not in ADMIN_ROLES and post.author_id != user.id:
            raise NewsService.NotAllowed()

    @staticmethod
    def _to_dict(post: NewsPost) -> dict:
        return {
            "id": str(post.id),
            "title": post.title,
            "body": post.body,
            "authorId": str(post.author_id) if post.author_id else None,
            "authorName": post.author_name,
            "createdAt": post.created_at.isoformat(),
            "updatedAt": post.updated_at.isoformat(),
        }
