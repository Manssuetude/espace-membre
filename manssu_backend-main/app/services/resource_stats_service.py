"""Opening statistics of resources, per resource and per member (admins only).

An opening is recorded when a member (or admin) opens a resource's detail. Opening the same resource
again within DEDUPE_WINDOW counts once, so a refresh or a double click does not inflate the figures."""
from datetime import date, datetime, timedelta
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.resource import Resource
from app.models.resource_view import ResourceView
from app.models.user import User

DEDUPE_WINDOW = timedelta(minutes=10)


class ResourceStatsService:
    def __init__(self, db: Session):
        self.db = db

    # --- recording ---------------------------------------------------------------------------------------

    def record_open(self, resource_id, user: User, now: Optional[datetime] = None) -> bool:
        """Count an opening. Guests are not tracked. False when ignored (guest, or a repeat within the window)."""
        if user.role == "guest":
            return False
        now = now or datetime.utcnow()
        recent = (
            self.db.query(ResourceView.id)
            .filter(
                ResourceView.resource_id == resource_id,
                ResourceView.user_id == user.id,
                ResourceView.opened_at > now - DEDUPE_WINDOW,
            )
            .first()
        )
        if recent:
            return False
        self.db.add(ResourceView(resource_id=resource_id, user_id=user.id, opened_at=now))
        self.db.commit()
        return True

    # --- reading ---------------------------------------------------------------------------------------------

    def _in_range(self, query, date_from: Optional[date], date_to: Optional[date]):
        if date_from:
            query = query.filter(ResourceView.opened_at >= datetime.combine(date_from, datetime.min.time()))
        if date_to:
            query = query.filter(ResourceView.opened_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time()))
        return query

    def per_resource(self, date_from: Optional[date], date_to: Optional[date], page: int, limit: int) -> dict:
        """Every resource with its openings, the most opened first (resources never opened included)."""
        views = self._in_range(
            self.db.query(
                ResourceView.resource_id.label("resource_id"),
                func.count(ResourceView.id).label("opens"),
                func.count(func.distinct(ResourceView.user_id)).label("members"),
                func.max(ResourceView.opened_at).label("last_opened"),
            ),
            date_from,
            date_to,
        ).group_by(ResourceView.resource_id).subquery()

        query = (
            self.db.query(
                Resource,
                func.coalesce(views.c.opens, 0),
                func.coalesce(views.c.members, 0),
                views.c.last_opened,
            )
            .outerjoin(views, views.c.resource_id == Resource.id)
            .filter(Resource.status == "approved")
        )
        total = query.count()
        rows = (
            query.order_by(func.coalesce(views.c.opens, 0).desc(), Resource.title, Resource.id)
            .offset((page - 1) * limit)
            .limit(limit)
            .all()
        )
        return {
            "data": [
                {
                    "resourceId": str(resource.id),
                    "title": resource.title,
                    "type": resource.type,
                    "sessionId": str(resource.session_id) if resource.session_id else None,
                    "opens": opens,
                    "uniqueMembers": members,
                    "lastOpenedAt": last.isoformat() if last else None,
                }
                for resource, opens, members, last in rows
            ],
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": (total + limit - 1) // limit,
        }

    def members_of_resource(self, resource_id: str, date_from: Optional[date], date_to: Optional[date]) -> Optional[List[dict]]:
        """Who opened this resource and how often. None when the resource does not exist."""
        if not self.db.query(Resource.id).filter(Resource.id == resource_id).first():
            return None
        rows = (
            self._in_range(
                self.db.query(
                    User,
                    func.count(ResourceView.id),
                    func.min(ResourceView.opened_at),
                    func.max(ResourceView.opened_at),
                )
                .join(ResourceView, ResourceView.user_id == User.id)
                .filter(ResourceView.resource_id == resource_id),
                date_from,
                date_to,
            )
            .group_by(User.id)
            .order_by(func.count(ResourceView.id).desc(), User.last_name, User.first_name)
            .all()
        )
        return [
            {
                "userId": str(user.id),
                "name": f"{user.first_name} {user.last_name}".strip(),
                "opens": opens,
                "firstOpenedAt": first.isoformat(),
                "lastOpenedAt": last.isoformat(),
            }
            for user, opens, first, last in rows
        ]

    def resources_of_member(self, user_id: str, date_from: Optional[date], date_to: Optional[date]) -> Optional[List[dict]]:
        """What this member opened. None when the member does not exist."""
        if not self.db.query(User.id).filter(User.id == user_id).first():
            return None
        rows = (
            self._in_range(
                self.db.query(Resource, func.count(ResourceView.id), func.max(ResourceView.opened_at))
                .join(ResourceView, ResourceView.resource_id == Resource.id)
                .filter(ResourceView.user_id == user_id),
                date_from,
                date_to,
            )
            .group_by(Resource.id)
            .order_by(func.count(ResourceView.id).desc(), Resource.title)
            .all()
        )
        return [
            {"resourceId": str(resource.id), "title": resource.title, "opens": opens, "lastOpenedAt": last.isoformat()}
            for resource, opens, last in rows
        ]
