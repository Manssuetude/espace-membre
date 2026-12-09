from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.permissions import BUREAU, admin_or_commission
from app.database import get_db
from app.dependencies import get_current_admin, get_current_user
from app.schemas.common import APIResponse
from app.services.governance_service import GovernanceService

router = APIRouter()

bureau_or_admin = admin_or_commission(BUREAU)
DocumentKind = Literal["bureau_minutes", "general_assembly"]


class OfficeRequest(BaseModel):
    userId: Optional[UUID] = None  # null empties the office
    since: Optional[date] = None


@router.get("", response_model=APIResponse)
async def get_governance(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """The Bureau page: who holds each office (president, vice president, secretary, treasurer) and who
    leads each commission. Readable by every member."""
    return APIResponse(success=True, data=GovernanceService(db).overview())


@router.put("/offices/{office}", response_model=APIResponse)
async def set_office(
    office: str, data: OfficeRequest, db: Session = Depends(get_db), current_user=Depends(get_current_admin)
):
    """Appoint someone to an office, or empty it with a null userId (admins). Traced."""
    try:
        result = GovernanceService(db).set_office(office, str(data.userId) if data.userId else None, data.since, current_user)
    except GovernanceService.UnknownOffice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Poste inconnu")
    except GovernanceService.InvalidHolder as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return APIResponse(success=True, data=result, message="Poste mis à jour")


@router.get("/documents", response_model=APIResponse)
async def list_documents(
    kind: Optional[DocumentKind] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Governance documents, newest first. Every member sees the minutes of general assemblies; the minutes
    of Bureau meetings are for the Bureau and the admins."""
    return APIResponse(success=True, data=GovernanceService(db).list_documents(current_user, kind, page, limit))


@router.post("/documents", response_model=APIResponse)
async def add_document(
    kind: DocumentKind = Form(...),
    title: str = Form(..., min_length=1, max_length=150),
    documentDate: date = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(bureau_or_admin),
):
    """Add a PDF (10 MB max, checked on its content). The Bureau and the admins. Traced."""
    try:
        document = GovernanceService(db).add_document(current_user, kind, title.strip(), documentDate, file)
    except GovernanceService.InvalidDocument as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return APIResponse(success=True, data=document, message="Document ajouté")


@router.delete("/documents/{document_id}", response_model=APIResponse)
async def delete_document(document_id: UUID, db: Session = Depends(get_db), current_user=Depends(bureau_or_admin)):
    if not GovernanceService(db).delete_document(str(document_id), current_user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document introuvable")
    return APIResponse(success=True, message="Document supprimé")
