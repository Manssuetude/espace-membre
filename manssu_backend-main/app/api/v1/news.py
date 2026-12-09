from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenException
from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.services.news_service import NewsService

router = APIRouter()


def _trimmed(value: Optional[str]) -> Optional[str]:
    return value.strip() if value is not None else value


class PublishRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    body: str = Field(..., min_length=1, max_length=5000)

    _trim = field_validator("title", "body", mode="after")(_trimmed)

    @field_validator("title", "body", mode="after")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Ce champ ne peut pas être vide")
        return value


class UpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=150)
    body: Optional[str] = Field(None, min_length=1, max_length=5000)

    _trim = field_validator("title", "body", mode="after")(_trimmed)


@router.get("", response_model=APIResponse)
async def list_news(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """The news feed, newest first, readable by every member."""
    return APIResponse(success=True, data=NewsService(db).list_posts(page, limit))


@router.post("", response_model=APIResponse)
async def publish_news(
    data: PublishRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Publish a post (the Bureau, commission leaders and admins). Members are notified in the app, and
    by mail unless they turned that off."""
    if not NewsService.can_publish(db, current_user):
        raise ForbiddenException("Réservé au Bureau, aux chefs de commission et aux administrateurs")
    post = NewsService(db).publish(current_user, data.title, data.body, background_tasks)
    return APIResponse(success=True, data=post, message="Actualité publiée")


@router.patch("/{post_id}", response_model=APIResponse)
async def update_news(
    post_id: UUID,
    data: UpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Edit a post (its author, or an admin)."""
    try:
        post = NewsService(db).update(str(post_id), current_user, data.title, data.body)
    except NewsService.NotAllowed:
        raise ForbiddenException("Seul l'auteur ou un administrateur peut modifier cette actualité")
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Actualité introuvable")
    return APIResponse(success=True, data=post, message="Actualité modifiée")


@router.delete("/{post_id}", response_model=APIResponse)
async def delete_news(post_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Delete a post (its author, or an admin)."""
    try:
        removed = NewsService(db).delete(str(post_id), current_user)
    except NewsService.NotAllowed:
        raise ForbiddenException("Seul l'auteur ou un administrateur peut supprimer cette actualité")
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Actualité introuvable")
    return APIResponse(success=True, message="Actualité supprimée")
