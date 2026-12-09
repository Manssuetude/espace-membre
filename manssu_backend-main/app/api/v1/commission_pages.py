from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenException
from app.database import get_db
from app.dependencies import get_current_admin, get_current_user
from app.models.commission import Commission
from app.schemas.common import APIResponse
from app.services.commission_page_service import CommissionPageService

router = APIRouter()

WorkStatus = Literal["planned", "in_progress", "done"]


def _https(value: str) -> str:
    value = value.strip()
    if not value.lower().startswith("https://") or len(value) < 12 or " " in value:
        raise ValueError("Le lien doit commencer par https://")
    return value


class WorkRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    description: Optional[str] = Field(None, max_length=2000)
    status: WorkStatus = "planned"
    dueDate: Optional[date] = None


class WorkUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=150)
    description: Optional[str] = Field(None, max_length=2000)
    status: Optional[WorkStatus] = None
    dueDate: Optional[date] = None


class LinkRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    url: str = Field(..., max_length=500)

    _https = field_validator("url")(_https)


class ClosedRequest(BaseModel):
    isClosed: bool


def _guard(exc: Exception) -> HTTPException:
    if isinstance(exc, CommissionPageService.NotAllowed):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Réservé au chef de la commission et aux administrateurs")
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission introuvable")


@router.get("/{commission_id}/page", response_model=APIResponse)
async def get_commission_page(commission_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """The commission page: description, members, ongoing work and media. A closed commission (the Bureau)
    is only visible to its own people and the admins."""
    try:
        return APIResponse(success=True, data=CommissionPageService(db).get_page(str(commission_id), current_user))
    except CommissionPageService.NotFound as exc:
        raise _guard(exc)


@router.put("/{commission_id}/closed", response_model=APIResponse)
async def set_closed(
    commission_id: UUID, data: ClosedRequest, db: Session = Depends(get_db), current_user=Depends(get_current_admin)
):
    """Close a commission (members are appointed, nobody can apply, the page is private) or reopen it. Admins only."""
    commission = db.query(Commission).filter(Commission.id == commission_id).first()
    if commission is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission introuvable")
    commission.is_closed = data.isClosed
    db.commit()
    return APIResponse(success=True, data={"isClosed": commission.is_closed})


@router.post("/{commission_id}/works", response_model=APIResponse)
async def add_work(
    commission_id: UUID, data: WorkRequest, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Add an ongoing piece of work (the commission leader and admins)."""
    try:
        work = CommissionPageService(db).add_work(
            str(commission_id), current_user, data.title.strip(), data.description, data.status, data.dueDate
        )
    except (CommissionPageService.NotFound, CommissionPageService.NotAllowed) as exc:
        raise _guard(exc)
    return APIResponse(success=True, data=work, message="Travail ajouté")


@router.patch("/{commission_id}/works/{work_id}", response_model=APIResponse)
async def update_work(
    commission_id: UUID, work_id: UUID, data: WorkUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    changes = data.model_dump(exclude_unset=True)
    try:
        work = CommissionPageService(db).update_work(str(commission_id), str(work_id), current_user, changes)
    except (CommissionPageService.NotFound, CommissionPageService.NotAllowed) as exc:
        raise _guard(exc)
    if work is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travail introuvable")
    return APIResponse(success=True, data=work, message="Travail mis à jour")


@router.delete("/{commission_id}/works/{work_id}", response_model=APIResponse)
async def delete_work(commission_id: UUID, work_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    try:
        removed = CommissionPageService(db).delete_work(str(commission_id), str(work_id), current_user)
    except (CommissionPageService.NotFound, CommissionPageService.NotAllowed) as exc:
        raise _guard(exc)
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travail introuvable")
    return APIResponse(success=True, message="Travail supprimé")


@router.post("/{commission_id}/media", response_model=APIResponse)
async def add_media_file(
    commission_id: UUID,
    title: str = Form(..., min_length=1, max_length=150),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Add an image or a PDF (5 MB max, checked on its content, 20 per commission)."""
    try:
        media = CommissionPageService(db).add_file(str(commission_id), current_user, title.strip(), file)
    except (CommissionPageService.NotFound, CommissionPageService.NotAllowed) as exc:
        raise _guard(exc)
    except CommissionPageService.InvalidMedia as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return APIResponse(success=True, data=media, message="Média ajouté")


@router.post("/{commission_id}/media/link", response_model=APIResponse)
async def add_media_link(
    commission_id: UUID, data: LinkRequest, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Add an external link (https only)."""
    try:
        media = CommissionPageService(db).add_link(str(commission_id), current_user, data.title.strip(), data.url)
    except (CommissionPageService.NotFound, CommissionPageService.NotAllowed) as exc:
        raise _guard(exc)
    except CommissionPageService.InvalidMedia as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return APIResponse(success=True, data=media, message="Lien ajouté")


@router.delete("/{commission_id}/media/{media_id}", response_model=APIResponse)
async def delete_media(commission_id: UUID, media_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    try:
        removed = CommissionPageService(db).delete_media(str(commission_id), str(media_id), current_user)
    except (CommissionPageService.NotFound, CommissionPageService.NotAllowed) as exc:
        raise _guard(exc)
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Média introuvable")
    return APIResponse(success=True, message="Média supprimé")
