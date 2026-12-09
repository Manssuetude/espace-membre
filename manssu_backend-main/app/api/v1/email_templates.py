from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_admin
from app.schemas.common import APIResponse
from app.services.email_template_service import (
    BODY_MAX_LENGTH,
    SUBJECT_MAX_LENGTH,
    EmailTemplateService,
)

router = APIRouter()


class UpdateTemplateRequest(BaseModel):
    subject: str = Field(..., min_length=1, max_length=SUBJECT_MAX_LENGTH)
    body: str = Field(..., min_length=1, max_length=BODY_MAX_LENGTH)


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="E-mail introuvable")


@router.get("", response_model=APIResponse)
async def list_templates(db: Session = Depends(get_db), current_user=Depends(get_current_admin)):
    """The editable emails (welcome mails), with their current text and attachments (admins)."""
    return APIResponse(success=True, data=EmailTemplateService(db).list_all())


@router.get("/{key}", response_model=APIResponse)
async def get_template(key: str, db: Session = Depends(get_db), current_user=Depends(get_current_admin)):
    try:
        return APIResponse(success=True, data=EmailTemplateService(db).get(key))
    except EmailTemplateService.UnknownTemplate:
        raise _not_found()


@router.put("/{key}", response_model=APIResponse)
async def update_template(
    key: str,
    data: UpdateTemplateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin),
):
    """Change the subject and text. Placeholders: {{first_name}}, {{last_name}}, {{app_url}}."""
    try:
        template = EmailTemplateService(db).update(key, data.subject.strip(), data.body.strip(), current_user)
    except EmailTemplateService.UnknownTemplate:
        raise _not_found()
    return APIResponse(success=True, data=template, message="E-mail mis à jour")


@router.delete("/{key}", response_model=APIResponse)
async def reset_template(key: str, db: Session = Depends(get_db), current_user=Depends(get_current_admin)):
    """Go back to the default text (attachments are kept)."""
    try:
        template = EmailTemplateService(db).reset(key, current_user)
    except EmailTemplateService.UnknownTemplate:
        raise _not_found()
    return APIResponse(success=True, data=template, message="Texte par défaut rétabli")


@router.get("/{key}/preview", response_model=APIResponse)
async def preview_template(key: str, db: Session = Depends(get_db), current_user=Depends(get_current_admin)):
    """The mail as the current admin would receive it, placeholders filled in. Nothing is sent."""
    try:
        rendered = EmailTemplateService(db).render(key, current_user, with_attachments=False)
    except EmailTemplateService.UnknownTemplate:
        raise _not_found()
    return APIResponse(success=True, data={"subject": rendered.subject, "bodyHtml": rendered.body_html})


@router.post("/{key}/attachments", response_model=APIResponse)
async def add_attachment(
    key: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin),
):
    """Attach a file (PDF, image, text document, 5 MB max, 5 per email) sent with every mail of this template."""
    try:
        attachment = EmailTemplateService(db).add_attachment(key, file, current_user)
    except EmailTemplateService.UnknownTemplate:
        raise _not_found()
    except EmailTemplateService.InvalidAttachment as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return APIResponse(success=True, data=attachment, message="Pièce jointe ajoutée")


@router.delete("/{key}/attachments/{attachment_id}", response_model=APIResponse)
async def delete_attachment(
    key: str,
    attachment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin),
):
    try:
        removed = EmailTemplateService(db).delete_attachment(key, str(attachment_id), current_user)
    except EmailTemplateService.UnknownTemplate:
        raise _not_found()
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pièce jointe introuvable")
    return APIResponse(success=True, message="Pièce jointe supprimée")
