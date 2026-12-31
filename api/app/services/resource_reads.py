"""Lectures des ressources côté membre (EM-089) : liste filtrée et ressources par séance.

Sorties de resource_service.py sans changer les réponses (tests/test_em089_reference.py).
"""
from datetime import date as date_type, datetime, timezone
from typing import List, Optional
from uuid import UUID

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Query, Session

from app.models.resource import Resource
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.resource import ResourceResponse, SessionResourceGroupResponse, SessionResourceSummary
from app.services.session_status import STATUSES, session_status as computed_session_status, status_is


def resource_out(resource: Resource) -> ResourceResponse:
    return ResourceResponse(
        id=str(resource.id),
        title=resource.title,
        description=resource.description,
        type=resource.type,
        link=resource.link,
        folderDescription=resource.folder_description,
        category=resource.category,
        sessionId=str(resource.session_id) if resource.session_id else None,
        kind=resource.kind,
        status=resource.status,
        reviewedBy=str(resource.reviewed_by) if resource.reviewed_by else None,
        reviewedAt=resource.reviewed_at.isoformat() if resource.reviewed_at else None,
        reviewNotes=resource.review_notes,
        filePath=resource.file_path,
        fileSize=resource.file_size,
        createdAt=resource.created_at.isoformat() if resource.created_at else None,
        updatedAt=resource.updated_at.isoformat() if resource.updated_at else None,
    )


def session_summary(session: SessionModel) -> SessionResourceSummary:
    return SessionResourceSummary(
        id=str(session.id),
        title=session.title,
        status=computed_session_status(session),
        date=session.date.isoformat() if session.date else None,
        type=session.type,
        theme=session.theme,
        createdAt=session.created_at.isoformat() if session.created_at else None,
    )


def page_of(data: list, total: int, page: int, limit: int) -> PaginatedResponse:
    return PaginatedResponse(
        data=data,
        total=total,
        page=page,
        limit=limit,
        totalPages=(total + limit - 1) // limit if limit else 0,
    )


def guest_sessions(db: Session, user_id) -> Optional[list]:
    """Séances d'un invité (il ne voit que leurs ressources) ; None pour un membre."""
    if not user_id:
        return None
    try:
        user_key = UUID(user_id) if isinstance(user_id, str) else user_id
    except (ValueError, TypeError):
        user_key = user_id
    user = db.query(User).filter(User.id == user_key).first()
    if not user or user.role != "guest":
        return None
    rows = db.query(SessionRegistration.session_id).filter(SessionRegistration.user_id == user_key).all()
    return [row.session_id for row in rows]


def _filtered_resources(query: Query, resource_type, kind, theme, status, search) -> Query:
    if resource_type:
        query = query.filter(Resource.type == resource_type)
    if kind:
        query = query.filter(Resource.kind == kind)
    if theme:
        query = query.join(SessionModel, Resource.session_id == SessionModel.id).filter(
            func.lower(SessionModel.theme) == theme.strip().lower()
        )
    if status and status != "all":
        query = query.filter(Resource.status == status)
    if search:
        term = f"%{search.lower()}%"
        query = query.filter(or_(Resource.title.ilike(term), Resource.description.ilike(term)))
    return query


def list_resources(
    db: Session,
    session_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    search: Optional[str] = None,
    status: Optional[str] = "approved",
    page: int = 1,
    limit: int = 10,
    user_id: Optional[str] = None,
    theme: Optional[str] = None,
    kind: Optional[str] = None,
) -> PaginatedResponse[ResourceResponse]:
    guest_ids = guest_sessions(db, user_id)
    if guest_ids is not None and not guest_ids:
        return page_of([], 0, page, limit)
    query = db.query(Resource)
    if guest_ids is not None:
        query = query.filter(Resource.session_id.in_(guest_ids))
    if session_id:
        session_uuid = UUID(session_id) if isinstance(session_id, str) else session_id
        query = query.filter(Resource.session_id == session_uuid)
        if guest_ids is not None and session_uuid not in guest_ids:
            return page_of([], 0, page, limit)
    query = _filtered_resources(query, resource_type, kind, theme, status, search)
    total = query.count()
    resources = query.order_by(Resource.created_at.desc()).offset((page - 1) * limit).limit(limit).all()
    return page_of([resource_out(r) for r in resources], total, page, limit)


def _filtered_sessions(query: Query, theme, start_date, end_date, session_status, only_past_sessions) -> Query:
    today = datetime.now(timezone.utc).date()
    if theme:
        query = query.filter(func.lower(SessionModel.theme) == theme.strip().lower())
    if start_date:
        query = query.filter(SessionModel.date >= start_date)
    if end_date:
        query = query.filter(SessionModel.date <= end_date)
    if session_status == "past":
        query = query.filter(and_(SessionModel.date.isnot(None), SessionModel.date < today))
    elif session_status and session_status != "all":
        # Statut calculé à l'heure de Paris (EM-016), jamais la colonne stockée.
        query = query.filter(status_is(session_status) if session_status in STATUSES else False)
    if only_past_sessions:
        query = query.filter(
            or_(
                SessionModel.status.in_(["completed", "cancelled"]),
                and_(SessionModel.date.isnot(None), SessionModel.date < today),
            )
        )
    return query.distinct()


def _groups(db: Session, sessions: List[SessionModel], resource_status: str) -> List[SessionResourceGroupResponse]:
    by_session: dict[str, list[ResourceResponse]] = {str(s.id): [] for s in sessions}
    resources = (
        db.query(Resource)
        .filter(Resource.session_id.in_([s.id for s in sessions]), Resource.status == resource_status)
        .order_by(Resource.created_at.desc())
        .all()
    )
    for resource in resources:
        key = str(resource.session_id)
        if key in by_session:
            by_session[key].append(resource_out(resource))
    return [
        SessionResourceGroupResponse(session=session_summary(s), resources=by_session[str(s.id)])
        for s in sessions
    ]


def resources_by_session(
    db: Session,
    start_date: Optional[date_type] = None,
    end_date: Optional[date_type] = None,
    session_status: Optional[str] = None,
    resource_status: str = "approved",
    only_past_sessions: bool = True,
    page: int = 1,
    limit: int = 10,
    user_id: Optional[str] = None,
    theme: Optional[str] = None,
) -> PaginatedResponse[SessionResourceGroupResponse]:
    guest_ids = guest_sessions(db, user_id)
    if guest_ids is not None and not guest_ids:
        return page_of([], 0, page, limit)
    query = db.query(SessionModel).join(Resource).filter(Resource.status == resource_status)
    if guest_ids is not None:
        query = query.filter(SessionModel.id.in_(guest_ids))
    query = _filtered_sessions(query, theme, start_date, end_date, session_status, only_past_sessions)
    total = query.order_by(None).count()
    sessions = (
        query.order_by(SessionModel.date.desc(), SessionModel.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    groups = _groups(db, sessions, resource_status) if sessions else []
    return page_of(groups, total, page, limit)
