"""Editable emails: their text, their attachments, and rendering them for one person.

The text is plain text written by admins. It is escaped before it becomes HTML, and the
{{placeholders}} are filled with escaped values, so neither an admin typo nor a member's name can
inject markup into a mail."""
import html
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.email_template import EmailTemplate, EmailTemplateAttachment
from app.models.user import User
from app.services.audit_service import AuditAction, AuditService
from app.services.email_template_defaults import DEFAULT_TEMPLATES, PLACEHOLDERS
from app.services.r2_storage_service import R2StorageService

logger = logging.getLogger(__name__)

SUBJECT_MAX_LENGTH = 255
BODY_MAX_LENGTH = 20000
MAX_ATTACHMENTS = 5
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024
ALLOWED_ATTACHMENT_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.oasis.opendocument.text",
}
STORAGE_FOLDER = "email-templates"
_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@dataclass(frozen=True)
class RenderedMail:
    subject: str
    body_html: str
    attachments: List[Dict] = field(default_factory=list)


class EmailTemplateService:
    class UnknownTemplate(KeyError):
        """No email is editable under this key."""

    class InvalidAttachment(ValueError):
        """The file type or size is not accepted, or the template has too many files already."""

    def __init__(self, db: Session):
        self.db = db

    # --- reading ------------------------------------------------------------------------------------

    def _check_key(self, key: str) -> None:
        if key not in DEFAULT_TEMPLATES:
            raise self.UnknownTemplate(key)

    def get(self, key: str) -> dict:
        self._check_key(key)
        row = self.db.query(EmailTemplate).filter(EmailTemplate.key == key).first()
        default = DEFAULT_TEMPLATES[key]
        attachments = self._attachments(key)
        updated_by = None
        if row and row.updated_by:
            editor = self.db.query(User).filter(User.id == row.updated_by).first()
            updated_by = editor.email if editor else None
        return {
            "key": key,
            "label": default["label"],
            "subject": row.subject if row else default["subject"],
            "body": row.body if row else default["body"],
            "isDefault": row is None,
            "placeholders": list(PLACEHOLDERS),
            "updatedAt": row.updated_at.isoformat() if row else None,
            "updatedBy": updated_by,
            "attachments": [
                {"id": str(a.id), "filename": a.filename, "contentType": a.content_type, "size": a.size}
                for a in attachments
            ],
        }

    def list_all(self) -> List[dict]:
        return [self.get(key) for key in DEFAULT_TEMPLATES]

    def _attachments(self, key: str) -> List[EmailTemplateAttachment]:
        return (
            self.db.query(EmailTemplateAttachment)
            .filter(EmailTemplateAttachment.template_key == key)
            .order_by(EmailTemplateAttachment.created_at)
            .all()
        )

    # --- editing --------------------------------------------------------------------------------------

    def update(self, key: str, subject: str, body: str, actor: User) -> dict:
        self._check_key(key)
        row = self.db.query(EmailTemplate).filter(EmailTemplate.key == key).first()
        before = {"subject": row.subject, "bodyLength": len(row.body)} if row else None
        if row is None:
            row = EmailTemplate(key=key, subject=subject, body=body)
            self.db.add(row)
        row.subject, row.body = subject, body
        row.updated_at = datetime.utcnow()
        row.updated_by = actor.id
        AuditService(self.db).record(
            actor, AuditAction.EMAIL_TEMPLATE_UPDATED, "email_template", key,
            target_label=DEFAULT_TEMPLATES[key]["label"],
            before=before, after={"subject": subject, "bodyLength": len(body)},
        )
        self.db.commit()
        return self.get(key)

    def reset(self, key: str, actor: User) -> dict:
        """Back to the default text. Attachments are kept."""
        self._check_key(key)
        row = self.db.query(EmailTemplate).filter(EmailTemplate.key == key).first()
        if row is not None:
            self.db.delete(row)
            AuditService(self.db).record(
                actor, AuditAction.EMAIL_TEMPLATE_RESET, "email_template", key,
                target_label=DEFAULT_TEMPLATES[key]["label"],
            )
            self.db.commit()
        return self.get(key)

    # --- attachments ----------------------------------------------------------------------------------------

    def add_attachment(self, key: str, upload: UploadFile, actor: User) -> dict:
        self._check_key(key)
        content_type = (upload.content_type or "").lower()
        if content_type not in ALLOWED_ATTACHMENT_TYPES:
            raise self.InvalidAttachment("Type de fichier non accepté (PDF, image, document texte)")
        if len(self._attachments(key)) >= MAX_ATTACHMENTS:
            raise self.InvalidAttachment(f"{MAX_ATTACHMENTS} pièces jointes au maximum par e-mail")

        upload.file.seek(0, 2)
        size = upload.file.tell()
        upload.file.seek(0)
        if size == 0:
            raise self.InvalidAttachment("Le fichier est vide")
        if size > min(MAX_ATTACHMENT_BYTES, settings.MAX_UPLOAD_SIZE):
            raise self.InvalidAttachment("Fichier trop volumineux (5 Mo au maximum)")

        reference, stored_size = R2StorageService().upload_upload_file(upload, STORAGE_FOLDER, key)
        attachment = EmailTemplateAttachment(
            template_key=key,
            filename=upload.filename or "piece-jointe",
            content_type=content_type,
            size=stored_size,
            file_reference=reference,
            uploaded_by=actor.id,
        )
        self.db.add(attachment)
        AuditService(self.db).record(
            actor, AuditAction.EMAIL_TEMPLATE_ATTACHMENT_ADDED, "email_template", key,
            target_label=DEFAULT_TEMPLATES[key]["label"], after={"filename": attachment.filename},
        )
        self.db.commit()
        return {"id": str(attachment.id), "filename": attachment.filename, "contentType": content_type, "size": stored_size}

    def delete_attachment(self, key: str, attachment_id: str, actor: User) -> bool:
        self._check_key(key)
        attachment = (
            self.db.query(EmailTemplateAttachment)
            .filter(EmailTemplateAttachment.id == attachment_id, EmailTemplateAttachment.template_key == key)
            .first()
        )
        if attachment is None:
            return False
        filename, reference = attachment.filename, attachment.file_reference
        self.db.delete(attachment)
        AuditService(self.db).record(
            actor, AuditAction.EMAIL_TEMPLATE_ATTACHMENT_REMOVED, "email_template", key,
            target_label=DEFAULT_TEMPLATES[key]["label"], before={"filename": filename},
        )
        self.db.commit()
        # After the commit: a failed storage delete must not bring the row back, it only leaves an orphan file
        try:
            R2StorageService().delete_file(reference)
        except Exception:
            logger.error("Could not delete email attachment %s from storage", reference, exc_info=True)
        return True

    # --- rendering ----------------------------------------------------------------------------------------------

    def render(self, key: str, user: User, with_attachments: bool = True) -> RenderedMail:
        template = self.get(key)
        values = {
            "first_name": user.first_name,
            "last_name": user.last_name,
            "app_url": settings.FRONTEND_BASE_URL.rstrip("/"),
        }
        subject = _PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), template["subject"])
        return RenderedMail(
            subject=subject,
            body_html=self._to_html(template["body"], values),
            attachments=self._load_attachments(key) if with_attachments else [],
        )

    @staticmethod
    def _to_html(text: str, values: Dict[str, str]) -> str:
        def fill(match: re.Match) -> str:
            name = match.group(1)
            if name not in values:
                return match.group(0)
            value = html.escape(str(values[name]))
            return f'<a href="{value}">{value}</a>' if name == "app_url" else value

        paragraphs = []
        for block in re.split(r"\n\s*\n", html.escape(text).strip()):
            paragraphs.append('<p style="margin: 0 0 16px;">' + _PLACEHOLDER.sub(fill, block).replace("\n", "<br>") + "</p>")
        return "".join(paragraphs)

    def _load_attachments(self, key: str) -> List[Dict]:
        files = []
        storage = R2StorageService()
        for attachment in self._attachments(key):
            try:
                files.append({"filename": attachment.filename, "content": storage.download(attachment.file_reference)})
            except Exception:
                # The mail must still go out: a welcome without its file beats no welcome
                logger.error("Could not attach %s to the %s mail", attachment.filename, key, exc_info=True)
        return files
