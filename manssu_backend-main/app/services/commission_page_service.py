"""The page of a commission: description, members, ongoing work and media.

Readable by every member, except closed commissions (the Bureau) whose page is for their own people and
the admins. The leader and the admins manage the work and the media."""
import logging
from datetime import date, datetime
from typing import List, Optional

from fastapi import UploadFile
from sqlalchemy import case
from sqlalchemy.orm import Session

from app.core.permissions import ADMIN_ROLES
from app.models.commission import Commission, CommissionMember
from app.models.commission_page import CommissionMedia, CommissionWork
from app.models.user import User
from app.services.r2_storage_service import R2StorageService

logger = logging.getLogger(__name__)

WORK_STATUSES = ("planned", "in_progress", "done")
MAX_MEDIA = 20
MAX_MEDIA_BYTES = 5 * 1024 * 1024
STORAGE_FOLDER = "commissions"


def sniff_media_type(head: bytes) -> Optional[tuple]:
    """(kind, content type) from the first bytes of the file, never from what the browser announced."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", "image/webp"
    if head.startswith(b"%PDF-"):
        return "document", "application/pdf"
    return None


class CommissionPageService:
    class NotFound(Exception):
        """No such commission, or a page this person may not see."""

    class NotAllowed(Exception):
        """Only the leader and the admins manage a commission page."""

    class InvalidMedia(ValueError):
        """File type, size or number of media not accepted."""

    def __init__(self, db: Session):
        self.db = db

    # --- access ------------------------------------------------------------------------------------------

    def _commission_for_reader(self, commission_id: str, user: User) -> Commission:
        commission = self.db.query(Commission).filter(Commission.id == commission_id).first()
        if commission is None:
            raise self.NotFound()
        if user.role in ADMIN_ROLES:
            return commission
        if commission.status != "active":
            raise self.NotFound()
        if commission.is_closed and not self._belongs(commission, user):
            raise self.NotFound()  # a closed page does not even reveal that it exists
        return commission

    def _commission_for_manager(self, commission_id: str, user: User) -> Commission:
        commission = self._commission_for_reader(commission_id, user)
        if not self.can_manage(commission, user):
            raise self.NotAllowed()
        return commission

    @staticmethod
    def can_manage(commission: Commission, user: User) -> bool:
        return user.role in ADMIN_ROLES or commission.leader_id == user.id

    def _belongs(self, commission: Commission, user: User) -> bool:
        if commission.leader_id == user.id:
            return True
        return (
            self.db.query(CommissionMember.id)
            .filter(CommissionMember.commission_id == commission.id, CommissionMember.user_id == user.id)
            .first()
            is not None
        )

    # --- the page ------------------------------------------------------------------------------------------

    def get_page(self, commission_id: str, user: User) -> dict:
        commission = self._commission_for_reader(commission_id, user)
        return {
            "id": str(commission.id),
            "name": commission.name,
            "description": commission.description,
            "status": commission.status,
            "isClosed": commission.is_closed,
            "canManage": self.can_manage(commission, user),
            "leader": self._person(commission.leader) if commission.leader and commission.leader.status == "active" else None,
            "members": self._members(commission),
            "works": [self._work(w) for w in self._works(commission)],
            "media": [self._media(m) for m in self._media_rows(commission)],
        }

    def _members(self, commission: Commission) -> List[dict]:
        users = (
            self.db.query(User)
            .join(CommissionMember, CommissionMember.user_id == User.id)
            .filter(CommissionMember.commission_id == commission.id, User.status == "active")
            .order_by(User.last_name, User.first_name)
            .all()
        )
        return [{**self._person(u), "isLeader": u.id == commission.leader_id} for u in users]

    @staticmethod
    def _person(user: User) -> dict:
        return {"id": str(user.id), "name": f"{user.first_name} {user.last_name}".strip(), "avatar": user.avatar_url}

    # --- ongoing work -----------------------------------------------------------------------------------------

    def _works(self, commission: Commission) -> List[CommissionWork]:
        order = case({"in_progress": 0, "planned": 1, "done": 2}, value=CommissionWork.status, else_=3)
        return (
            self.db.query(CommissionWork)
            .filter(CommissionWork.commission_id == commission.id)
            .order_by(order, CommissionWork.due_date.asc().nulls_last(), CommissionWork.created_at)
            .all()
        )

    @staticmethod
    def _work(work: CommissionWork) -> dict:
        return {
            "id": str(work.id),
            "title": work.title,
            "description": work.description,
            "status": work.status,
            "dueDate": work.due_date.isoformat() if work.due_date else None,
            "updatedAt": work.updated_at.isoformat(),
        }

    def add_work(self, commission_id: str, user: User, title: str, description: Optional[str], status: str, due_date: Optional[date]) -> dict:
        commission = self._commission_for_manager(commission_id, user)
        work = CommissionWork(
            commission_id=commission.id, title=title, description=description or None, status=status,
            due_date=due_date, created_by=user.id,
        )
        self.db.add(work)
        self.db.commit()
        return self._work(work)

    def update_work(self, commission_id: str, work_id: str, user: User, changes: dict) -> Optional[dict]:
        commission = self._commission_for_manager(commission_id, user)
        work = self._get_work(commission, work_id)
        if work is None:
            return None
        for field, value in changes.items():
            setattr(work, {"dueDate": "due_date"}.get(field, field), value)
        work.updated_at = datetime.utcnow()
        self.db.commit()
        return self._work(work)

    def delete_work(self, commission_id: str, work_id: str, user: User) -> bool:
        commission = self._commission_for_manager(commission_id, user)
        work = self._get_work(commission, work_id)
        if work is None:
            return False
        self.db.delete(work)
        self.db.commit()
        return True

    def _get_work(self, commission: Commission, work_id: str) -> Optional[CommissionWork]:
        return (
            self.db.query(CommissionWork)
            .filter(CommissionWork.id == work_id, CommissionWork.commission_id == commission.id)
            .first()
        )

    # --- media -----------------------------------------------------------------------------------------------------

    def _media_rows(self, commission: Commission) -> List[CommissionMedia]:
        return (
            self.db.query(CommissionMedia)
            .filter(CommissionMedia.commission_id == commission.id)
            .order_by(CommissionMedia.created_at.desc())
            .all()
        )

    def _media(self, media: CommissionMedia) -> dict:
        if media.kind == "link":
            url = media.url
        else:
            try:
                url = R2StorageService().generate_signed_url(media.file_reference)
            except Exception:
                logger.error("Could not sign the URL of commission media %s", media.id, exc_info=True)
                url = None
        return {
            "id": str(media.id),
            "kind": media.kind,
            "title": media.title,
            "url": url,
            "contentType": media.content_type,
            "size": media.size,
            "createdAt": media.created_at.isoformat(),
        }

    def _check_room(self, commission: Commission) -> None:
        if self.db.query(CommissionMedia).filter(CommissionMedia.commission_id == commission.id).count() >= MAX_MEDIA:
            raise self.InvalidMedia(f"{MAX_MEDIA} médias au maximum par commission")

    def add_file(self, commission_id: str, user: User, title: str, upload: UploadFile) -> dict:
        commission = self._commission_for_manager(commission_id, user)
        self._check_room(commission)
        head = upload.file.read(16)
        upload.file.seek(0, 2)
        size = upload.file.tell()
        upload.file.seek(0)
        if size == 0:
            raise self.InvalidMedia("Le fichier est vide")
        if size > MAX_MEDIA_BYTES:
            raise self.InvalidMedia("Fichier trop volumineux (5 Mo au maximum)")
        sniffed = sniff_media_type(head)
        if sniffed is None:
            raise self.InvalidMedia("Format non accepté : image PNG, JPEG, WebP ou PDF")
        kind, content_type = sniffed

        reference, stored_size = R2StorageService().upload_upload_file(upload, STORAGE_FOLDER, str(commission.id))
        media = CommissionMedia(
            commission_id=commission.id, kind=kind, title=title, file_reference=reference,
            content_type=content_type, size=stored_size, uploaded_by=user.id,
        )
        self.db.add(media)
        self.db.commit()
        return self._media(media)

    def add_link(self, commission_id: str, user: User, title: str, url: str) -> dict:
        commission = self._commission_for_manager(commission_id, user)
        self._check_room(commission)
        media = CommissionMedia(commission_id=commission.id, kind="link", title=title, url=url, uploaded_by=user.id)
        self.db.add(media)
        self.db.commit()
        return self._media(media)

    def delete_media(self, commission_id: str, media_id: str, user: User) -> bool:
        commission = self._commission_for_manager(commission_id, user)
        media = (
            self.db.query(CommissionMedia)
            .filter(CommissionMedia.id == media_id, CommissionMedia.commission_id == commission.id)
            .first()
        )
        if media is None:
            return False
        reference = media.file_reference
        self.db.delete(media)
        self.db.commit()
        if reference:
            # After the commit: a failed storage delete only leaves an orphan file
            try:
                R2StorageService().delete_file(reference)
            except Exception:
                logger.error("Could not delete commission media file %s", reference, exc_info=True)
        return True
